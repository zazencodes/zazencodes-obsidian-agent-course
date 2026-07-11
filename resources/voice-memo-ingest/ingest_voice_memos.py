#!/usr/bin/env python3
"""Transcribe new Apple Voice Memos into the vault's Voice/transcripts/ folder.

State is tracked by a single plain-text file, `Voice/ingested.txt`: one source
recording filename per line. A recording is ingested only if its filename is not
already listed there. There is no database and no per-recording bookkeeping note.

By default only the most recent RECENT_WINDOW recordings are inspected, so a
routine run does a small, bounded amount of work (the common case is 0-2 new
memos). Pass --all for a full-history backfill or repair sweep.

Stdlib-only and Python 3.9-compatible so it can run under the system Python and
inherit Full Disk Access from the terminal app. See README.md for the mandatory
Full Disk Access setup.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

DEFAULT_VAULT = Path("/Users/you/obsidian/YourVault")
DEFAULT_RECORDINGS_DIR = (
    Path.home()
    / "Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings"
)
DEFAULT_VOICE_SUBDIR = "Voice/transcripts"
DEFAULT_MIN_AGE_SECONDS = 120

# Default number of most-recent recordings to inspect per run. The typical use is
# pulling in the last memo or two, so we only diff the newest few against the
# ledger rather than rescanning the whole history every time. --all lifts this.
DEFAULT_RECENT_WINDOW = 20

# Transcripts come back as one long unbroken paragraph. We break them onto
# readable source lines (one sentence per line, long sentences soft-wrapped at
# this column). Cosmetic only — Obsidian reflows the text on display. --wrap-width 0
# disables the width cap.
DEFAULT_WRAP_WIDTH = 80

# Plain-text ledger of ingested recording filenames, one per line, kept next to
# Voice.md (i.e. directly under the Voice/ folder, not inside transcripts/).
INGESTED_FILENAME = "ingested.txt"

# Transcription + diarization run in this project's uv venv (heavy ML deps:
# mlx-whisper + pyannote.audio), invoked as a subprocess so this orchestrator can
# stay stdlib-only. Paths are resolved relative to this file so the tool is
# self-contained.
_SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_VENV_PYTHON = _SCRIPT_DIR.parent / ".venv" / "bin" / "python"
DEFAULT_TRANSCRIBE_TOOL = _SCRIPT_DIR / "transcribe_diarize.py"

# Voice Memo stems look like "20260703 120153-6F84CE5A" or, for edited/composed
# recordings, "20260203 131803" (no hex suffix).
STEM_RE = re.compile(r"^(?P<date>\d{8}) (?P<time>\d{6})(?:-(?P<hex>[0-9A-Fa-f]{8}))?$")

# Characters that are illegal or awkward in filenames across macOS/Obsidian.
_ILLEGAL_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

# Codex CLI used to generate note titles. Resolved lazily; if unavailable the
# ingester falls back to a timestamp-based name (see build_note/main).
DEFAULT_CODEX_BIN = shutil.which("codex") or "codex"

# How much of the transcript we show the model when asking for a title. A small
# leading chunk is enough to summarise and keeps the prompt cheap.
TITLE_CHAR_LIMIT = 800


class IngestError(Exception):
    """Fatal, user-actionable error (e.g. protected folder unreadable)."""


def parse_recorded(stem: str) -> Optional[datetime]:
    """Parse the recording datetime from a Voice Memo filename stem."""
    m = STEM_RE.match(stem)
    if not m:
        return None
    try:
        return datetime.strptime(
            f"{m.group('date')} {m.group('time')}", "%Y%m%d %H%M%S"
        )
    except ValueError:
        return None


def check_recordings_readable(recordings_dir: Path) -> None:
    """Fail loudly with FDA guidance if the protected folder cannot be listed."""
    if not recordings_dir.exists():
        raise IngestError(
            f"Recordings folder not found: {recordings_dir}\n"
            "Enable iCloud Voice Memos sync and open the Voice Memos app once."
        )
    try:
        # Touch the directory listing; PermissionError => missing Full Disk Access.
        next(iter(recordings_dir.iterdir()), None)
    except PermissionError as exc:
        raise IngestError(
            f"Cannot read {recordings_dir}\n"
            "This is a Full Disk Access (TCC) block, not a missing file.\n"
            "Grant Full Disk Access to your terminal app and RESTART it.\n"
            "See README.md > Permissions."
        ) from exc


def list_recordings(recordings_dir: Path) -> list[Path]:
    """Return top-level .m4a recording files with a parseable stem, chronological."""
    recordings = []
    for path in recordings_dir.glob("*.m4a"):
        if not path.is_file():
            continue
        if parse_recorded(path.stem) is None:
            continue
        recordings.append(path)
    recordings.sort(key=lambda p: p.stem)  # stem sorts chronologically
    return recordings


def load_ingested(ingested_file: Path) -> set:
    """Read the ingested-filenames ledger: one recording filename per line."""
    if not ingested_file.exists():
        return set()
    lines = ingested_file.read_text(encoding="utf-8").splitlines()
    return {line.strip() for line in lines if line.strip()}


def append_ingested(ingested_file: Path, filename: str) -> None:
    """Append one recording filename to the ledger, creating it if needed."""
    ingested_file.parent.mkdir(parents=True, exist_ok=True)
    with ingested_file.open("a", encoding="utf-8") as f:
        f.write(filename + "\n")


def clean_title(raw: str) -> Optional[str]:
    """Sanitise a model-generated title into a filename- and Obsidian-safe string."""
    title = raw.strip().strip("\"'").strip()
    title = _ILLEGAL_FILENAME_RE.sub("", title)
    title = re.sub(r"\s+", " ", title).strip(" .")
    if not title:
        return None
    return title[:80].strip(" .") or None


def generate_title(text: str, *, codex_bin: str) -> Optional[str]:
    """Ask Codex for a short title from the start of the transcript.

    Runs `codex exec` non-interactively with low reasoning effort, from an empty
    temp dir (so it does not pull the vault's AGENTS.md into context) and reading
    back only the final message via `-o`. Any failure returns None so the caller
    can fall back to a timestamp-based name — titling must never block ingest.
    """
    snippet = text.strip()[:TITLE_CHAR_LIMIT]
    if not snippet:
        return None

    prompt = (
        "Write a concise, descriptive title (3-8 words) for a voice memo, based "
        "on the transcript excerpt below. Reply with ONLY the title: no quotes, "
        "no surrounding punctuation.\n\n"
        f"Transcript:\n{snippet}"
    )

    with tempfile.TemporaryDirectory(prefix="voice-memo-title-") as tmp:
        out_file = Path(tmp) / "title.txt"
        cmd = [
            "codex",
            "exec",
            "--skip-git-repo-check",
            "-s",
            "read-only",
            "-c",
            "model_reasoning_effort=low",
            "--color",
            "never",
            "-o",
            str(out_file),
            prompt,
        ]
        try:
            # stdin=DEVNULL: `codex exec` reads stdin for extra input and would
            # otherwise block (until the timeout) when stdin is an open pipe with
            # no EOF, such as when chained after another subprocess.
            subprocess.run(
                cmd,
                check=True,
                text=True,
                capture_output=True,
                timeout=120,
                cwd=tmp,
                stdin=subprocess.DEVNULL,
            )
            raw = out_file.read_text(encoding="utf-8")
        except subprocess.TimeoutExpired:
            print("  (titling: codex timed out)", file=sys.stderr)
            return None
        except subprocess.CalledProcessError as exc:
            detail = (exc.stderr or exc.stdout or "").strip().splitlines()
            tail = detail[-1] if detail else f"exit {exc.returncode}"
            print(f"  (titling: codex failed — {tail})", file=sys.stderr)
            return None
        except OSError as exc:
            print(f"  (titling: cannot run codex — {exc})", file=sys.stderr)
            return None

    return clean_title(raw)


def note_filename(recorded: datetime, title: Optional[str]) -> str:
    """Human/Obsidian-friendly note name: date prefix + AI title (or fallback)."""
    date = recorded.strftime("%Y-%m-%d")
    if title:
        return f"{date} {title}.md"
    return f"{recorded.strftime('%Y-%m-%d %H-%M-%S')} Voice Memo.md"


def unique_path(voice_dir: Path, filename: str) -> Path:
    """Return a non-colliding path in voice_dir, appending ' 2', ' 3', ... if needed."""
    candidate = voice_dir / filename
    if not candidate.exists():
        return candidate
    stem = candidate.stem
    suffix = candidate.suffix
    n = 2
    while True:
        candidate = voice_dir / f"{stem} {n}{suffix}"
        if not candidate.exists():
            return candidate
        n += 1


def transcribe(
    audio_path: Path, *, venv_python: Path, tool_path: Path, diarize: bool
) -> dict:
    """Transcribe + diarize a recording, returning the tool's JSON payload.

    The recording is copied out of Apple's protected container into a temp dir
    first; we never write into the Voice Memos folder. `transcribe_diarize.py`
    (run under the project venv) writes a single <stem>.diarized.json alongside
    the copy, which we read back and then discard. The payload has `text`,
    `duration`, `diarized`, `num_speakers`, and speaker-labelled `turns`.
    """
    with tempfile.TemporaryDirectory(prefix="voice-memo-ingest-") as tmp:
        tmp_dir = Path(tmp)
        tmp_audio = tmp_dir / audio_path.name
        shutil.copy2(audio_path, tmp_audio)

        cmd = [
            str(venv_python),
            str(tool_path),
            str(tmp_audio),
            "--out-dir",
            str(tmp_dir),
        ]
        if not diarize:
            cmd.append("--no-diarize")

        try:
            subprocess.run(
                cmd,
                check=True,
                text=True,
                capture_output=True,
                stdin=subprocess.DEVNULL,
            )
        except FileNotFoundError as exc:
            raise IngestError(
                f"Venv Python not found: {venv_python}\n"
                "Create the transcription venv: `cd Agents/scripts && uv sync`.\n"
                "See README.md > Diarization setup."
            ) from exc
        except subprocess.CalledProcessError as exc:
            raise IngestError(
                f"Transcription/diarization failed for {audio_path.name}:\n"
                f"{exc.stderr or exc.stdout}"
            ) from exc

        payload_path = tmp_dir / f"{tmp_audio.stem}.diarized.json"
        if not payload_path.exists():
            raise IngestError(
                f"Transcriber produced no output for {audio_path.name} "
                f"(expected {payload_path.name})."
            )
        try:
            return json.loads(payload_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise IngestError(
                f"Could not read transcriber output for {audio_path.name}: {exc}"
            ) from exc


def format_timestamp(total_seconds: float) -> str:
    """Render seconds as M:SS or H:MM:SS."""
    total = max(0, int(total_seconds))
    hours, remainder = divmod(total, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


# Split on the whitespace that follows sentence-ending punctuation, keeping the
# punctuation attached to its sentence. Good enough for spoken transcripts; the
# odd abbreviation ("Mr. Smith") may split, which is harmless here.
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def wrap_transcript(text: str, width: int) -> str:
    """Break a transcript paragraph onto readable source lines.

    One sentence per line; any sentence longer than `width` is soft-wrapped at
    word boundaries so no source line runs too long. Purely cosmetic for the
    Markdown source — Obsidian reflows it on display. Pass width <= 0 to keep
    sentence-per-line without the width cap.
    """
    text = " ".join(text.split())  # collapse any existing whitespace/newlines
    if not text:
        return text

    lines = []
    for sentence in _SENTENCE_SPLIT_RE.split(text):
        if width > 0 and len(sentence) > width:
            lines.append(
                textwrap.fill(
                    sentence,
                    width=width,
                    break_long_words=False,
                    break_on_hyphens=False,
                )
            )
        else:
            lines.append(sentence)
    return "\n".join(lines)


def render_body(payload: dict, wrap_width: int = DEFAULT_WRAP_WIDTH) -> list:
    """Render the transcript body: one source of truth, diarized when useful.

    - No speech           -> a placeholder line.
    - >= 2 speakers        -> speaker-labelled blocks, timestamped at each change.
    - Single speaker / no diarization -> plain transcript (timestamps add noise).

    Transcript text is broken onto readable lines via wrap_transcript(wrap_width).
    """
    text = str(payload.get("text", "")).strip()
    if not text:
        return ["*(No speech detected.)*", ""]

    turns = payload.get("turns") or []
    num_speakers = payload.get("num_speakers") or 0
    if turns and num_speakers >= 2:
        lines = []
        for turn in turns:
            speaker = turn.get("speaker", "Speaker ?")
            stamp = format_timestamp(turn.get("start", 0))
            turn_text = str(turn.get("text", "")).strip()
            if not turn_text:
                continue
            lines.append(f"**{speaker}** · {stamp}")
            lines.append(wrap_transcript(turn_text, wrap_width))
            lines.append("")
        return lines

    return [wrap_transcript(text, wrap_width), ""]


def build_note(
    *,
    recorded: datetime,
    source_path: Path,
    payload: dict,
    title: Optional[str],
    wrap_width: int = DEFAULT_WRAP_WIDTH,
) -> str:
    """Render the Markdown note (minimal YAML frontmatter + transcript)."""
    heading = title or f"{recorded.strftime('%Y-%m-%d %H-%M-%S')} Voice Memo"
    duration = payload.get("duration")
    num_speakers = payload.get("num_speakers")

    fm = [
        "---",
        f'title: "{heading}"',
        f'source_file: "{source_path.name}"',
        f"recorded: {recorded.strftime('%Y-%m-%dT%H:%M:%S')}",
    ]
    if duration is not None:
        fm.append(f"duration_seconds: {duration}")
    if isinstance(num_speakers, int) and num_speakers > 0:
        fm.append(f"speakers: {num_speakers}")
    fm += ["---", ""]

    body = [f"# {heading}", ""]
    body += render_body(payload, wrap_width)

    return "\n".join(fm) + "\n".join(body) + "\n"


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ingest_voice_memos",
        description="Transcribe new Apple Voice Memos into the vault's Voice/transcripts/ folder.",
    )
    parser.add_argument(
        "--vault",
        type=Path,
        default=DEFAULT_VAULT,
        help="Vault root; notes go to <vault>/Voice.",
    )
    parser.add_argument(
        "--voice-subdir",
        default=DEFAULT_VOICE_SUBDIR,
        help="Output subfolder within the vault (default: Voice/transcripts).",
    )
    parser.add_argument(
        "--recordings-dir",
        type=Path,
        default=DEFAULT_RECORDINGS_DIR,
        help="Apple Voice Memos recordings folder.",
    )
    parser.add_argument(
        "--venv-python",
        type=Path,
        default=DEFAULT_VENV_PYTHON,
        help="Python in the transcription venv (Agents/scripts/.venv).",
    )
    parser.add_argument(
        "--transcribe-tool",
        type=Path,
        default=DEFAULT_TRANSCRIBE_TOOL,
        help="Path to transcribe_diarize.py.",
    )
    parser.add_argument(
        "--codex-bin",
        default=DEFAULT_CODEX_BIN,
        help="Codex CLI used to generate note titles.",
    )
    parser.add_argument(
        "--no-title",
        action="store_true",
        help="Skip AI titling; name notes by timestamp only.",
    )
    parser.add_argument(
        "--no-diarize",
        action="store_true",
        help="Skip speaker diarization; write plain transcripts only.",
    )
    parser.add_argument(
        "--wrap-width",
        type=int,
        default=DEFAULT_WRAP_WIDTH,
        metavar="N",
        help=f"Soft-wrap transcript lines at N columns "
        f"(default {DEFAULT_WRAP_WIDTH}; 0 disables the width cap, "
        f"keeping one sentence per line).",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Inspect every recording, not just the most recent window. "
        "Use for a full backfill/repair; slower and may transcribe "
        "a large backlog.",
    )
    parser.add_argument(
        "--recent",
        type=int,
        default=DEFAULT_RECENT_WINDOW,
        metavar="N",
        help=f"Inspect only the N most recent recordings "
        f"(default {DEFAULT_RECENT_WINDOW}). Ignored when --all is set.",
    )
    parser.add_argument(
        "--since",
        metavar="YYYYMMDD",
        default=None,
        help="Skip recordings before this date.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Process at most N recordings this run (oldest first).",
    )
    parser.add_argument(
        "--min-age-seconds",
        type=int,
        default=DEFAULT_MIN_AGE_SECONDS,
        help="Skip files modified in the last N seconds (mid-sync guard).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List pending recordings; do not transcribe or write.",
    )
    parser.add_argument(
        "--mark-ingested",
        action="store_true",
        help="Append pending recordings' filenames to ingested.txt "
        "without transcribing or writing any notes. Remove a line "
        "from ingested.txt to re-queue that recording.",
    )
    args = parser.parse_args(argv)

    since_dt = None
    if args.since:
        try:
            since_dt = datetime.strptime(args.since, "%Y%m%d")
        except ValueError:
            print(
                f"ERROR: --since must be YYYYMMDD, got {args.since!r}", file=sys.stderr
            )
            return 2

    voice_dir = args.vault / args.voice_subdir
    ingested_file = voice_dir.parent / INGESTED_FILENAME

    try:
        check_recordings_readable(args.recordings_dir)
    except IngestError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    already = load_ingested(ingested_file)
    now = time.time()

    # list_recordings() is chronological ascending, so the newest recordings are
    # at the tail. Unless --all is set, restrict the scan to the most recent
    # window: routine runs then only diff a handful of filenames against the
    # ledger instead of walking the whole history.
    recordings = list_recordings(args.recordings_dir)
    if args.all or args.recent <= 0:
        window = recordings
    else:
        window = recordings[-args.recent :]

    pending = []
    for path in window:
        if path.name in already:
            continue
        recorded = parse_recorded(path.stem)
        if recorded is None:
            continue
        if since_dt is not None and recorded < since_dt:
            continue
        try:
            st = path.stat()
        except OSError:
            continue
        if st.st_size == 0:
            continue  # empty/failed recording — nothing to transcribe
        if now - st.st_mtime < args.min_age_seconds:
            continue  # possibly still syncing
        pending.append((recorded, path))

    if args.limit is not None:
        pending = pending[: args.limit]

    if not pending:
        scope = (
            "all recordings"
            if (args.all or args.recent <= 0)
            else f"newest {len(window)}"
        )
        print(
            f"Nothing to ingest ({scope} checked; "
            f"{len(already)} already in {ingested_file})."
        )
        return 0

    print(f"{len(pending)} recording(s) to ingest into {voice_dir}")
    if args.dry_run:
        # Titles need the transcript, which we don't produce on a dry run — show
        # the timestamp fallback name so we don't spend tokens just to preview.
        for recorded, path in pending:
            print(f"  [dry-run] {path.name}  ->  {note_filename(recorded, None)}")
        return 0

    if args.mark_ingested:
        for recorded, path in pending:
            append_ingested(ingested_file, path.name)
            print(f"  Marked {path.name} (no transcript written)")
        return 0

    voice_dir.mkdir(parents=True, exist_ok=True)
    failures = 0
    for recorded, path in pending:
        print(f"Transcribing {path.name} ...")
        try:
            payload = transcribe(
                path,
                venv_python=args.venv_python,
                tool_path=args.transcribe_tool,
                diarize=not args.no_diarize,
            )
        except IngestError as exc:
            failures += 1
            print(f"  ERROR: {exc}", file=sys.stderr)
            continue

        text = str(payload.get("text", "")).strip()
        title = None
        if text and not args.no_title:
            title = generate_title(text, codex_bin=args.codex_bin)
            if title is None:
                print("  (titling failed; using timestamp name)", file=sys.stderr)

        note = build_note(
            recorded=recorded,
            source_path=path,
            payload=payload,
            title=title,
            wrap_width=args.wrap_width,
        )
        out_path = unique_path(voice_dir, note_filename(recorded, title))
        out_path.write_text(note, encoding="utf-8")
        append_ingested(ingested_file, path.name)
        num_speakers = payload.get("num_speakers")
        if not text:
            marker = " (no speech detected)"
        elif isinstance(num_speakers, int) and num_speakers >= 2:
            marker = f" ({num_speakers} speakers)"
        else:
            marker = ""
        print(f"  Saved {out_path.name}{marker}")

    if failures:
        print(f"Completed with {failures} failure(s).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
