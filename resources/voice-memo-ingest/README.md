# Voice Memo Ingest

Transcribes new Apple Voice Memos and files them as Markdown notes in the vault's
`Voice/transcripts/` folder.

Recordings made on an iPhone sync to this Mac via **iCloud → Voice Memos**. You
run [`ingest_voice_memos.py`](./ingest_voice_memos.py) on demand; it finds
recordings that have not been transcribed yet, transcribes **and diarizes** them
locally, and writes one note per recording into `Voice/transcripts/`.

Two Python processes are involved on purpose:

- **`ingest_voice_memos.py`** — stdlib-only and inherits the terminal app's Full
  Disk Access grant needed to read Apple's protected container. It finds new
  recordings and writes notes, but does no ML itself.
- **`transcribe_diarize.py`** — runs in a dedicated **uv venv** (`Agents/scripts/.venv`)
  with the heavy ML deps: **mlx-whisper** (Apple-Silicon Whisper, word-level
  timestamps) + **pyannote.audio** (speaker diarization). The ingest script
  shells out to it per recording.

```
iPhone Voice Memos
      │  iCloud "Voice Memos" sync
      ▼
Mac local container  ~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings/
      │  on-demand run  →  ingest_voice_memos.py   (runs in your terminal, has FDA)
      ▼
copy .m4a out of Apple's container  →  transcribe_diarize.py   (Agents/scripts/.venv)
      │        mlx-whisper (large-v3-turbo, word timestamps)
      │        pyannote.audio (speaker-diarization-community-1)
      │        merge words + speaker turns → <stem>.diarized.json
      ▼
Voice/transcripts/YYYY-MM-DD <AI title>.md   (one diarized transcript + frontmatter)
```

The transcript is a **single source of truth**: one diarized transcript with a
timestamp at each speaker change — not a plain copy plus a timestamped copy. A
solo memo (one detected speaker) is rendered as plain text, since timestamps and
speaker labels add nothing there.

Which recordings have already been ingested is tracked separately, in a single
plain-text ledger `Voice/ingested.txt` — see *How "already ingested" is
tracked* below.

---

## ⚠️ Permissions — READ THIS FIRST

Apple stores Voice Memos inside a **TCC-protected** container. A process that has
not been granted **Full Disk Access (FDA)** cannot read it — `ls` returns
`Operation not permitted` even though you own the files. **Nothing in this
pipeline works until the reading process has FDA.**

The protected path:

```
~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings/
```

### Grant FDA to your terminal (running the script by hand, or via Claude/Codex)

Whatever **app hosts your terminal** must have Full Disk Access. TCC attributes
access to the top-level app, and child processes (tmux, zsh, `claude`, `codex`,
`python`) inherit it.

1. **System Settings → Privacy & Security → Full Disk Access**
2. Click **+** and add the terminal app you use, or toggle it on if listed:
   - **Ghostty** — `/Applications/Ghostty.app`
   - or Terminal / iTerm / WezTerm / VS Code, whichever hosts your shell
3. **Fully quit and reopen that app** (⌘Q). The grant only applies to newly
   launched processes — an already-running terminal stays blocked.
4. Verify:
   ```bash
   ls ~/Library/Group\ Containers/group.com.apple.VoiceMemos.shared/Recordings/
   ```
   Success = you see `.m4a` files. Failure = `Operation not permitted`.

> **Giving an AI agent (Claude Code / Codex) access:** the agent runs commands
> inside your terminal, so it inherits the terminal app's FDA grant. You do
> **not** grant FDA to `claude`/`codex` directly — grant it to the terminal app
> hosting them (step 2), then restart that app. If you switch terminals, grant
> the new one.

### Why not just scrape Apple's transcripts?

Apple's Voice Memos app can show transcripts, but only through its UI — there is
no clean, stable API, and recording titles have been encrypted since iOS 17 /
macOS Sonoma. Transcribing the audio ourselves is the reliable path.

---

## Diarization setup (venv + HuggingFace model)

Transcription and speaker diarization run in a **dedicated uv venv** at
`Agents/scripts/.venv`. It is not committed (see `.gitignore`) and is **excluded
from the GCS vault backup** (`sync_vault_gcs.sh`) — it is large (torch/pyannote)
and machine-specific. Recreate it with `uv sync`.

### 1. Create the venv

```bash
cd ~/obsidian/YourVault/Agents/scripts
uv sync            # reads pyproject.toml, builds .venv with mlx-whisper + pyannote.audio
```

### 2. Accept the diarization model terms (one time, per HF account)

Diarization uses **`pyannote/speaker-diarization-community-1`**, a *gated*
HuggingFace model. You must accept its terms once, logged in as the HF account
whose token you use:

1. Visit <https://hf.co/pyannote/speaker-diarization-community-1> and accept the
   user conditions.
2. That's it — this pyannote 4.x pipeline bundles segmentation + embedding, so
   it's a single repo to accept (the older `speaker-diarization-3.1` needed two).

### 3. Provide a HuggingFace token

The token only authenticates the **one-time model download**; inference from the
local cache (`~/.cache/huggingface`) needs no network. Store it in a local `.env`
so runs pick it up without a secret in any committed file:

```bash
cd ~/obsidian/YourVault/Agents/scripts
printf 'HUGGINGFACE_TOKEN=%s\n' "hf_your_token_here" > .env
chmod 600 .env
```

`transcribe_diarize.py` loads `Agents/scripts/.env` via `python-dotenv` with
`override=True`, so this value wins over any inherited env var. `.env` is
git-ignored **and** excluded from the GCS backup. Resolution order if `.env` is
absent: `--hf-token`, then `HUGGINGFACE_TOKEN` / `HF_TOKEN` env.

### 4. Verify

```bash
cd ~/obsidian/YourVault/Agents/scripts
# Transcribe + diarize a single file straight to JSON (no vault writes):
.venv/bin/python voice-memo-ingest/transcribe_diarize.py /path/to/some.m4a --out-dir /tmp
cat /tmp/some.diarized.json
```

A `403 / GatedRepoError` here means step 2 or 3 is incomplete. If diarization
can't run, the ingest job **fails the recording** (no note is written) and
retries on the next run — so once access is granted, the backlog diarizes itself.
Use `--no-diarize` on the ingest script to fall back to plain transcripts.

---

## How "already ingested" is tracked (no database)

State lives in a single plain-text ledger, **`Voice/ingested.txt`** (next to
`Voice.md`, one level up from `Voice/transcripts/`) — **not** in the notes
themselves. One recording filename per line:

```
20260703 120153-6F84CE5A.m4a
20260703 130013-7283CD95.m4a
```

- Every Voice Memo file is named `YYYYMMDD HHMMSS-XXXXXXXX.m4a`. The stem
  (e.g. `20260703 120153-6F84CE5A`) is a stable unique id and encodes the real
  recording time. (`mtime` is **not** reliable — for iCloud-synced files it is
  the sync-down time, not the recording time.)
- On every run the script reads `ingested.txt` into a set and transcribes only
  the recordings whose filename is not already listed.
- After a note is written (or a recording is marked ingested — see
  `--mark-ingested`), its filename is appended to `ingested.txt`.
- **Bounded scan:** by default only the **20 most recent** recordings are diffed
  against the ledger (`--recent N` to change the window). The common case — a
  run with nothing new — then costs one directory listing and 20
  set lookups, no matter how large the history grows. Pass `--all` to scan the
  entire history (needed only for a backfill or to pick up an old recording that
  was never ingested).

This keeps the vault itself free of bookkeeping: `Voice/transcripts/` holds only
real transcript notes, one small text file is the whole ledger. To re-ingest a
recording, delete its line from `ingested.txt` (and its note, if one exists) —
it becomes pending again on the next run.

---

## Requirements

- **macOS** (Apple Silicon) with Voice Memos iCloud sync enabled (iPhone + Mac).
- **`uv`** — builds the transcription venv (`Agents/scripts/.venv`) from
  `Agents/scripts/pyproject.toml`. See *Diarization setup*.
- **`ffmpeg`** on `PATH` (mlx-whisper / pyannote shell out to it to decode audio;
  `brew install ffmpeg`).
- **HuggingFace account + accepted model terms + cached token** — for the gated
  diarization model. See *Diarization setup*.
- Whisper model `mlx-community/whisper-large-v3-turbo` (~1.5 GB) and the pyannote
  model download once to `~/.cache/huggingface` on first use.
- **Full Disk Access** — see above.

The ingest script (`ingest_voice_memos.py`) imports only the Python standard
library, so it runs on `/usr/bin/python3`. All ML dependencies live in the venv,
behind the `transcribe_diarize.py` subprocess.

---

## Usage

```bash
cd ~/obsidian/YourVault/Agents/scripts/voice-memo-ingest

# See what WOULD be ingested, without transcribing or writing:
./ingest_voice_memos.py --dry-run

# Normal run — checks the 20 most recent recordings, ingests any not yet done:
./ingest_voice_memos.py

# Scan the ENTIRE history, not just the recent window (backfill / repair):
./ingest_voice_memos.py --all

# Widen the window for one run (e.g. you recorded a burst of memos):
./ingest_voice_memos.py --recent 50

# Only recordings on/after a date (useful for the first run):
./ingest_voice_memos.py --all --since 20260701

# Cap how many are processed this run (spread out a big backlog):
./ingest_voice_memos.py --all --limit 5

# Include very fresh files that the age guard would skip (for testing a memo
# you just recorded):
./ingest_voice_memos.py --min-age-seconds 0
```

Key options (`--help` for the full list):

| Option | Default | Purpose |
|---|---|---|
| `--all` | off | Scan the whole recording history instead of just the recent window (backfill/repair) |
| `--recent N` | 20 | Inspect only the N most recent recordings; ignored with `--all` |
| `--dry-run` | off | List pending recordings; do not transcribe or write |
| `--mark-ingested` | off | Append pending recordings' filenames to `ingested.txt` without transcribing or writing any notes. Remove a line from `ingested.txt` to re-queue that recording. |
| `--since YYYYMMDD` | none | Skip recordings before this date |
| `--limit N` | none | Process at most N recordings this run (oldest first) |
| `--min-age-seconds N` | 120 | Skip files modified in the last N s (avoid mid-sync files) |
| `--recordings-dir` | Apple container | Override the source folder |
| `--vault` | YourVault path | Override the vault root (output goes to `<vault>/Voice/transcripts`) |
| `--no-title` | off | Skip AI titling; name notes by timestamp |
| `--codex-bin` | `codex` on `PATH` | Codex CLI used to generate titles |
| `--no-diarize` | off | Skip speaker diarization; write plain transcripts only |
| `--wrap-width N` | 80 | Soft-wrap transcript lines at N columns; `0` disables the width cap (one sentence per line either way) |
| `--venv-python` | `../.venv/bin/python` | Python in the transcription venv |
| `--transcribe-tool` | `./transcribe_diarize.py` | Path to the transcribe+diarize tool |

### On-demand / agent runs

For a routine "transcribe my new voice memos" request, the whole job is:

```bash
~/obsidian/YourVault/Agents/scripts/voice-memo-ingest/ingest_voice_memos.py --dry-run   # preview
~/obsidian/YourVault/Agents/scripts/voice-memo-ingest/ingest_voice_memos.py             # ingest
```

No arguments are needed — it diffs the 20 most recent recordings against
`Voice/ingested.txt` and writes any missing notes. It is safe to run repeatedly
whenever you want to pick up new memos.
Reach for the options in the table above only when a run surfaces a permissions
error, a fresh recording the age guard skips, or an older un-ingested recording
that falls outside the recent window (use `--all`).

### First-run backlog

If you have a backlog of historical recordings, a normal run only looks at the
recent window. The backlog is **not** touched unless you pass `--all`. Choose one:

- **Backfill everything:** `./ingest_voice_memos.py --all` (some are long —
  expect minutes of work).
- **Only recent + going forward:** `./ingest_voice_memos.py --all --since 20260101`
- **Drain gradually:** `./ingest_voice_memos.py --all --limit N`, repeated.
- **Skip the backlog entirely, start clean from today:** `./ingest_voice_memos.py --all --mark-ingested`
  appends every pending recording's filename to `ingested.txt` — no transcription,
  no notes written — so later runs only ever pick up new memos from here on.
  Delete a line from `ingested.txt` later to re-queue that one recording for a
  real transcript.

---

## Output note format

One note per recording, written to `Voice/transcripts/YYYY-MM-DD <AI title>.md`. The title is
generated from the transcript (see *AI titling* below); the frontmatter is kept
minimal. The body is a **single** diarized transcript — no duplicated
plain/timestamped copies.

Transcript text is broken onto readable source lines: one sentence per line, and
any sentence longer than the wrap width (default 80 columns, `--wrap-width N`;
`0` disables the width cap) is soft-wrapped at word boundaries. This keeps the
Markdown source narrow and diff-friendly; Obsidian reflows it on display.

**Conversation (>= 2 speakers)** — one block per speaker turn, timestamped only
where the speaker changes:

```markdown
---
title: "Recording Consent at the Doctor"
source_file: "20260703 120153-6F84CE5A.m4a"
recorded: 2026-07-03T12:01:53             # parsed from the filename, not mtime
duration_seconds: 14
speakers: 2
---
# Recording Consent at the Doctor

**Speaker 1** · 0:00
I kind of like the obviousness and transparency around when things are being
recorded. But like, I don't want to be halfway through a doctor's appointment
and then pull this out.

**Speaker 2** · 0:12
So you don't want to ask him if you're recording?

**Speaker 1** · 0:13
No.
```

**Solo memo (one speaker)** — plain transcript, no labels or timestamps (the
`speakers: 1` field still records the count), one sentence per line:

```markdown
# Action Button Setup Notes

<clean transcript, one sentence per line, long sentences soft-wrapped>
```

| Field | Meaning |
|---|---|
| `title` | AI-generated title (also the H1). Falls back to `YYYY-MM-DD HH-MM-SS Voice Memo` if titling is skipped or fails. |
| `source_file` | Original `.m4a` name in Apple's container. Recorded for provenance; the actual dedup key is this same filename tracked in `Voice/ingested.txt` (see *How "already ingested" is tracked*). |
| `recorded` | True recording time, parsed from the filename. |
| `duration_seconds` | Transcript duration, from the mlx-whisper result. Omitted if unknown. |
| `speakers` | Number of distinct speakers pyannote detected. Omitted for no-speech notes and `--no-diarize` runs. |

### AI titling

Titles come from `codex exec`, piggy-backing on the local Codex subscription. To
keep the call cheap the script sends only the first ~800 characters of the
transcript, runs with `model_reasoning_effort=low`, and executes from an empty
temp dir (with `--skip-git-repo-check`) so Codex doesn't pull the vault's
`AGENTS.md` into context. The final title is read back via `codex exec -o`.

Titling never blocks ingest: if `codex` is missing, errors, or times out, the
note is still written with the timestamp fallback name. Pass `--no-title` to skip
the AI step entirely, or `--codex-bin` to point at a specific Codex binary.

`Speaker 1`, `Speaker 2`, … are assigned in order of first appearance. Diarization
does not know real names — rename them by hand in the note if you like (it won't
be re-ingested). Recordings with no intelligible audio still get a note (body
`*(No speech detected.)*`) so they are not retried on every run. Editing a note's
body is safe; deleting a note causes it to be re-created on the next run.

---

## Setting this up on a new machine

1. Turn on **iCloud Voice Memos** on the iPhone and the new Mac
   (System Settings → your name → iCloud → See All → Voice Memos). Open the
   Voice Memos app once on the Mac so it appears and starts syncing.
2. Build the transcription venv and grant model access (see *Diarization
   setup*): `cd Agents/scripts && uv sync`, accept the pyannote model terms, and
   `hf auth login`. Confirm with the `transcribe_diarize.py` verify step.
3. Confirm the recordings path exists:
   `ls ~/Library/Group\ Containers/group.com.apple.VoiceMemos.shared/Recordings/`
   (this will be blocked until the next step).
4. **Grant FDA** — Full Disk Access to your terminal app; quit + reopen it.
5. Run `./ingest_voice_memos.py --dry-run` to verify access and see pending files.
6. Do a first backfill (see *First-run backlog*).

The script ships with a placeholder vault location. Edit `DEFAULT_VAULT` or
override it with `--vault`; use `--recordings-dir` if your recordings live
somewhere else.

---

## Troubleshooting

- **`Operation not permitted` / `Voice Memos folder not readable`** — the running
  process lacks Full Disk Access. Grant the terminal app and **restart it**.
  Remember FDA only takes effect for processes started *after* the grant.
- **`Venv Python not found`** — the venv is missing. `cd Agents/scripts && uv sync`.
- **`403` / `GatedRepoError` / diarization fails** — the HF model terms aren't
  accepted for your token's account, or no token is available to the process. See
  *Diarization setup* (accept terms + `hf auth login`). Until fixed, recordings
  fail and are retried; or run with `--no-diarize` for plain transcripts.
- **`ffmpeg` not found** — `brew install ffmpeg`; ensure `/opt/homebrew/bin` is on
  your `PATH`.
- **Model download on first run** — the first run pulls the large-v3-turbo model
  (~1.5 GB) and the pyannote model. Subsequent runs are fast.
- **A note came out empty** (`No speech detected`) — the recording had no
  intelligible audio (some backlog files are 0-byte or near-silent). The note is
  still written so it is not retried on every run.

---

## Files

| File | Purpose |
|---|---|
| `ingest_voice_memos.py` | Orchestrator: finds new recordings, writes notes (stdlib-only, Python 3.9+, runs under `/usr/bin/python3`) |
| `transcribe_diarize.py` | Transcribe + diarize one file → `<stem>.diarized.json` (runs in `Agents/scripts/.venv`) |
| `README.md` | This file |
| `../pyproject.toml` | uv project defining the transcription venv deps |
| `../../../Voice/ingested.txt` | The ledger: one ingested recording filename per line |
