#!/usr/bin/env python3
"""Transcribe an audio file AND diarize it (who spoke when) into one artifact.

This runs inside the project's uv venv (`Agents/scripts/.venv`), which has the
heavy ML deps: **mlx-whisper** (Apple-Silicon Whisper, word-level timestamps) and
**pyannote.audio** (speaker diarization). It is invoked as a subprocess by
`ingest_voice_memos.py`, which stays stdlib-only and therefore cannot import
these dependencies directly.

The output is a SINGLE JSON artifact, `<stem>.diarized.json`, written next to the
input (or into `--out-dir`). It is the single source of truth the note is built
from: a plain transcript plus speaker-labelled `turns`, where a new turn (and
thus a timestamp) begins only when the speaker changes.

    {
      "text": "full plain transcript ...",
      "language": "en",
      "duration": 14,
      "diarized": true,
      "num_speakers": 2,
      "turns": [
        {"start": 0.0,  "end": 11.5, "speaker": "Speaker 1", "text": "..."},
        {"start": 11.5, "end": 13.0, "speaker": "Speaker 2", "text": "..."},
        {"start": 13.0, "end": 14.1, "speaker": "Speaker 1", "text": "No."}
      ]
    }

With `--no-diarize` (or a single detected speaker) the note falls back to plain
text; diarization detail only earns its keep once >= 2 people are talking.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import warnings
from pathlib import Path
from typing import Any, Optional

# pyannote/torch emit harmless UserWarnings (e.g. std() dof on short segments)
# that only clutter terminal output.
warnings.filterwarnings("ignore", category=UserWarning)

# Load Agents/scripts/.env so the gated-model download authenticates without a
# token in the environment or a committed secret. override=True lets the .env
# value win over any inherited HUGGINGFACE_TOKEN/HF_TOKEN.
try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=True)
except ImportError:
    pass

# pyannote 4.x recommended open pipeline. A single gated HF repo to accept (vs.
# two for the older speaker-diarization-3.1). See README > Diarization setup.
DEFAULT_DIARIZE_MODEL = "pyannote/speaker-diarization-community-1"
DEFAULT_WHISPER_MODEL_REPO = "mlx-community/whisper-large-v3-turbo"
DEFAULT_LANGUAGE = "en"


class ToolError(Exception):
    """Fatal, user-actionable error (bad input, missing model access, etc.)."""


def log(msg: str) -> None:
    """Progress/diagnostics go to stderr; stdout stays clean for the caller."""
    print(msg, file=sys.stderr, flush=True)


def format_timestamp(total_seconds: float) -> str:
    """Render seconds as M:SS or H:MM:SS."""
    total = max(0, int(total_seconds))
    hours, remainder = divmod(total, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


def resolve_token(explicit: Optional[str]) -> Optional[str]:
    """Find a HuggingFace token, or None to let huggingface_hub use its cache.

    Order: --hf-token, then HUGGINGFACE_TOKEN / HF_TOKEN env (interactive runs).
    Returning None is fine: from_pretrained falls back to the token cached by
    `hf auth login` (~/.cache/huggingface/token), so authentication does not
    require a secret in a committed file.
    """
    return (
        explicit
        or os.environ.get("HUGGINGFACE_TOKEN")
        or os.environ.get("HF_TOKEN")
        or None
    )


def transcribe(audio_path: Path, *, model_repo: str, language: str) -> dict[str, Any]:
    """Transcribe with mlx-whisper, requesting word-level timestamps."""
    try:
        import mlx_whisper
    except ImportError as exc:  # pragma: no cover - env guard
        raise ToolError(
            "mlx-whisper is not installed in this venv. Run `uv sync` in "
            "Agents/scripts. See README > Diarization setup."
        ) from exc

    try:
        return mlx_whisper.transcribe(
            str(audio_path),
            path_or_hf_repo=model_repo,
            language=language,
            word_timestamps=True,
            condition_on_previous_text=True,
        )
    except Exception as exc:  # noqa: BLE001 - surface any decode/model failure
        raise ToolError(f"Transcription failed for {audio_path.name}: {exc}") from exc


def load_audio_waveform(audio_path: Path):
    """Load audio as a mono 16 kHz float32 torch tensor via mlx-whisper's loader.

    Reusing mlx_whisper.audio.load_audio (ffmpeg under the hood) means pyannote
    is fed the exact same samples Whisper saw, and we avoid a second, separate
    audio-decoding code path / format quirks with .m4a.
    """
    import numpy as np
    import torch
    from mlx_whisper.audio import SAMPLE_RATE, load_audio

    audio = load_audio(str(audio_path))  # mlx.core.array, mono, 16 kHz
    # load_audio returns an mlx array; torch.from_numpy needs a real ndarray.
    audio = np.ascontiguousarray(np.asarray(audio, dtype=np.float32))
    waveform = torch.from_numpy(audio).unsqueeze(0)  # (1, num_samples)
    return waveform, SAMPLE_RATE


def diarize(
    audio_path: Path,
    *,
    model: str,
    token: Optional[str],
    num_speakers: Optional[int],
) -> list[tuple[float, float, str]]:
    """Return [(start, end, raw_speaker_label)] speaker turns, chronological."""
    try:
        import torch
        from pyannote.audio import Pipeline
    except ImportError as exc:  # pragma: no cover - env guard
        raise ToolError(
            "pyannote.audio is not installed in this venv. Run `uv sync` in "
            "Agents/scripts. See README > Diarization setup."
        ) from exc

    try:
        pipeline = Pipeline.from_pretrained(model, token=token)
    except Exception as exc:  # noqa: BLE001
        raise ToolError(
            f"Could not load diarization model {model!r}. This is almost always "
            "gated-model access or a missing token.\n"
            f"  1. Log in as the token's HF account and accept terms: https://hf.co/{model}\n"
            "  2. Cache the token for scheduled runs: `hf auth login` (or set "
            "HUGGINGFACE_TOKEN for interactive runs).\n"
            f"Underlying error: {exc}"
        ) from exc

    if pipeline is None:
        raise ToolError(
            f"Diarization model {model!r} returned no pipeline (gated access not "
            f"granted for this token). Accept terms at https://hf.co/{model}."
        )

    waveform, sample_rate = load_audio_waveform(audio_path)
    audio_input = {"waveform": waveform, "sample_rate": sample_rate}
    kwargs: dict[str, Any] = {}
    if num_speakers:
        kwargs["num_speakers"] = num_speakers

    # Prefer Apple GPU (MPS); fall back to CPU if a kernel is unsupported.
    devices = ["cpu"]
    if torch.backends.mps.is_available():
        devices = ["mps", "cpu"]

    last_exc: Optional[Exception] = None
    output = None
    for device in devices:
        try:
            pipeline.to(torch.device(device))
            output = pipeline(audio_input, **kwargs)
            break
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            log(f"  diarization on {device} failed ({exc}); trying next device")
    else:
        raise ToolError(f"Diarization failed on all devices: {last_exc}")

    # pyannote 4.x returns a DiarizeOutput wrapper; .speaker_diarization is the
    # pyannote.core.Annotation. Older versions return the Annotation directly.
    annotation = getattr(output, "speaker_diarization", output)

    turns = [
        (float(segment.start), float(segment.end), str(label))
        for segment, _, label in annotation.itertracks(yield_label=True)
    ]
    turns.sort(key=lambda t: (t[0], t[1]))
    return turns


def segment_span(segment: dict[str, Any]) -> Optional[tuple[float, float, str]]:
    """Return (start, end, text) for a whisper segment, preferring word bounds."""
    text = str(segment.get("text", "")).strip()
    if not text:
        return None
    words = [
        w for w in (segment.get("words") or [])
        if isinstance(w, dict) and w.get("start") is not None and w.get("end") is not None
    ]
    if words:
        start = min(float(w["start"]) for w in words)
        end = max(float(w["end"]) for w in words)
    else:
        start = float(segment.get("start", 0.0))
        end = float(segment.get("end", start))
    return start, end, text


def carve_turns(
    dia_turns: list[tuple[float, float, str]]
) -> list[tuple[float, float, str]]:
    """Flatten pyannote's (possibly overlapping) turns into a one-speaker-per-
    instant timeline where, in any overlap, the SHORTER (more specific) turn wins.

    pyannote often emits a long "blanket" turn for the dominant speaker with the
    other speaker's turns nested inside it. Carving subtracts those nested spans
    from the blanket, so the minority speaker actually owns their moments instead
    of being drowned out by the blanket's total overlap. Fully deterministic.
    """
    if not dia_turns:
        return []
    points = sorted({p for t in dia_turns for p in (t[0], t[1])})
    carved: list[tuple[float, float, str]] = []
    for a, b in zip(points, points[1:]):
        if b <= a:
            continue
        mid = (a + b) / 2
        covering = [t for t in dia_turns if t[0] <= mid <= t[1]]
        if not covering:
            continue  # gap: nobody is speaking here
        # Shortest turn wins; deterministic tie-break by earliest start, then label.
        label = min(covering, key=lambda t: (t[1] - t[0], t[0], t[2]))[2]
        if carved and carved[-1][2] == label and abs(carved[-1][1] - a) < 1e-6:
            carved[-1] = (carved[-1][0], b, label)  # extend the run
        else:
            carved.append((a, b, label))
    return carved


def dominant_speaker(
    start: float, end: float, carved: list[tuple[float, float, str]]
) -> Optional[str]:
    """Speaker owning the most time in [start, end] over the carved timeline."""
    if not carved:
        return None
    totals: dict[str, float] = {}
    for c_start, c_end, label in carved:
        overlap = min(end, c_end) - max(start, c_start)
        if overlap > 0:
            totals[label] = totals.get(label, 0.0) + overlap
    if totals:
        # Max total time; deterministic tie-break by label.
        return sorted(totals, key=lambda k: (-totals[k], k))[0]
    # No overlap at all (phrase in a diarization gap): nearest carved span center.
    center = (start + end) / 2
    return min(carved, key=lambda c: abs(((c[0] + c[1]) / 2) - center))[2]


def build_turns(
    result: dict[str, Any], dia_turns: list[tuple[float, float, str]]
) -> list[dict[str, Any]]:
    """Merge diarization with whisper *segments* into speaker-labelled turns.

    Speakers are assigned per whisper phrase (over the carved timeline), so a
    speaker change can only land on a phrase boundary — never mid-sentence.
    Consecutive phrases with the same speaker collapse into one turn (a timestamp
    per speaker change). Raw pyannote labels are renamed "Speaker N" in order of
    first appearance.
    """
    carved = carve_turns(dia_turns)

    label_map: dict[str, str] = {}

    def friendly(raw: str) -> str:
        if raw not in label_map:
            label_map[raw] = f"Speaker {len(label_map) + 1}"
        return label_map[raw]

    blocks: list[dict[str, Any]] = []
    prev_raw: Optional[str] = None
    for segment in result.get("segments") or []:
        if not isinstance(segment, dict):
            continue
        span = segment_span(segment)
        if span is None:
            continue
        start, end, text = span
        raw = dominant_speaker(start, end, carved)
        if raw is None:
            raw = prev_raw or "SPEAKER_00"
        prev_raw = raw
        speaker = friendly(raw)

        if blocks and blocks[-1]["speaker"] == speaker:
            blocks[-1]["end"] = end
            blocks[-1]["_parts"].append(text)
        else:
            blocks.append(
                {"start": start, "end": end, "speaker": speaker, "_parts": [text]}
            )

    return [
        {
            "start": round(block["start"], 2),
            "end": round(block["end"], 2),
            "speaker": block["speaker"],
            "text": " ".join(block["_parts"]).strip(),
        }
        for block in blocks
    ]


def duration_seconds(result: dict[str, Any]) -> Optional[int]:
    """Best-effort recording duration from the last segment end."""
    end = 0.0
    for segment in result.get("segments") or []:
        if isinstance(segment, dict) and isinstance(segment.get("end"), (int, float)):
            end = max(end, float(segment["end"]))
    return int(round(end)) if end > 0 else None


def build_payload(
    result: dict[str, Any],
    dia_turns: Optional[list[tuple[float, float, str]]],
) -> dict[str, Any]:
    """Assemble the single-source-of-truth JSON payload."""
    text = str(result.get("text", "")).strip()
    payload: dict[str, Any] = {
        "text": text,
        "language": result.get("language"),
        "duration": duration_seconds(result),
        "diarized": dia_turns is not None,
        "num_speakers": None,
        "turns": [],
    }
    if not text:
        return payload  # no speech: nothing to diarize
    if dia_turns is None:
        return payload  # diarization disabled: plain text only
    turns = build_turns(result, dia_turns)
    payload["turns"] = turns
    payload["num_speakers"] = len({turn["speaker"] for turn in turns})
    return payload


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="transcribe_diarize",
        description="Transcribe + diarize one audio file into a single JSON artifact.",
    )
    parser.add_argument("audio", type=Path, help="Audio file to process.")
    parser.add_argument(
        "--out-dir", type=Path, default=None,
        help="Directory for <stem>.diarized.json (default: alongside the input).",
    )
    parser.add_argument("--language", default=DEFAULT_LANGUAGE, help="Whisper language code.")
    parser.add_argument("--whisper-model", default=DEFAULT_WHISPER_MODEL_REPO)
    parser.add_argument("--diarize-model", default=DEFAULT_DIARIZE_MODEL)
    parser.add_argument("--hf-token", default=None, help="HuggingFace token (else env/cache).")
    parser.add_argument(
        "--num-speakers", type=int, default=None,
        help="Hint the exact speaker count (default: auto-detect).",
    )
    parser.add_argument(
        "--no-diarize", action="store_true",
        help="Transcribe only; skip diarization (plain transcript).",
    )
    args = parser.parse_args(argv)

    audio_path = args.audio.expanduser()
    if not audio_path.is_file():
        print(f"ERROR: input file not found: {audio_path}", file=sys.stderr)
        return 2

    out_dir = (args.out_dir or audio_path.parent).expanduser()
    out_path = out_dir / f"{audio_path.stem}.diarized.json"

    try:
        log(f"Transcribing {audio_path.name} ...")
        result = transcribe(
            audio_path, model_repo=args.whisper_model, language=args.language
        )

        dia_turns: Optional[list[tuple[float, float, str]]] = None
        if args.no_diarize:
            log("  diarization disabled (--no-diarize)")
        elif not str(result.get("text", "")).strip():
            log("  no speech detected; skipping diarization")
        else:
            log("  diarizing (speaker turns) ...")
            dia_turns = diarize(
                audio_path,
                model=args.diarize_model,
                token=resolve_token(args.hf_token),
                num_speakers=args.num_speakers,
            )
            log(f"  found {len({t[2] for t in dia_turns})} speaker(s), "
                f"{len(dia_turns)} turn(s)")

        payload = build_payload(result, dia_turns)
    except ToolError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    log(f"Saved {out_path}")
    # Echo the artifact path on stdout for easy scripting.
    print(out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
