# AGENTS.md

Personal knowledge base / second brain built in Obsidian. The vault is version-controlled with git. No build step, no tests — content is the product.

## Project Instructions

- Never delete or overwrite notes without explicit user confirmation.
- Prefer editing existing notes over creating new ones.
- Use Obsidian wiki-link syntax `[[Note Name]]` for internal links.
- File names use title case with spaces (e.g. `Reading List.md`).
- Tasks inside notes use Obsidian checkbox syntax: `- [ ] task`.

## Vault Shape

```
YourVault/
├── Home.md                  # entry point / nav hub
├── Agents/                  # agent-facing content (not human notes)
│   ├── skills/
│   │   └── daily-note-review/   # skill: symlinked into ./.claude/skills & ./.agents/skills
│   ├── references/
│   │   └── Kanban Demo Board/   # canonical kanban board example (pull in only when needed)
│   ├── pi-vault-agent/           # interactive terminal agent scoped to this vault (Pi)
│   ├── scripts/                  # vault maintenance and backup scripts
│   ├── daily-review.md      # reference doc for the daily review workflow
│   └── Templates/           # Obsidian templates (daily note, etc.)
├── Daily/                   # daily capture notes (YYYY-MM-DD.md)
├── Areas/                   # ongoing life domains (no end date)
│   ├── Admin/               # personal admin, accounts, cell, signatures
│   ├── Business/            # business ideas, marketing, freelance
│   │   ├── Communities/, Growth Strategy/, Job Application Notes/, Mindset/, Product Design/, Self Promotion/
│   ├── Culture/             # books, film, art
│   │   ├── Bonsai/, Book Fragments/, Books/, Good Words/, Manifestos/, Movie Log/, Quote Collection/
│   ├── Dating/
│   ├── Exercise/            # fitness, sport → Exercises/
│   ├── Family/              # → Guinness/
│   ├── Food & Drink/        # → Recipes/, Whole Food & Supplement Facts/
│   ├── Health & Body/
│   ├── Home/                # → Cleaning/, Design/
│   ├── Investing/           # → Investing Checklist/
│   ├── Japanese Language/   # → JPop Music Translations/
│   ├── Mindfulness/
│   ├── Music/               # → Karaoke/, My Songs/
│   ├── Network/             # contacts, relationships → Members/, People/
│   ├── Performance/         # personal effectiveness → Decisions/, Flow State/, Habits/, Life Vision/, Mantras/, Mindfulness/, Practice/, Routine [2022]/, Stoic Philosophy/
│   ├── Prompts (Master List)/
│   ├── Shop/                # → Purchase Research/
│   ├── Skill/
│   ├── Social/              # → Socializing/
│   ├── Software/
│   ├── Sport/
│   ├── Travel/              # → Travel Japan/
│   └── ...
├── Projects/                # active, time-boxed work
│   ├── ZazenCodes/          # YouTube creator brand (main project)
│   │   ├── Video Board/     # video pipeline & tasks
│   │   ├── Business Board/  # strategy & growth tasks
│   │   ├── Course Board/    # course planning
│   │   ├── Marketing SOP/   # blog & social SOPs
│   │   ├── Notes/           # dated log notes: calls, decisions, one-off admin (see Project Notes below)
│   │   ├── re Link by ZazenCodes/  # newsletter product
│   │   ├── Swipe Library/   # thumbnails & copy swipes
│   │   └── ...
│   └── Emanator/            # AI / agent-related project
├── Life in Flow/            # daily OS: routines, identity, values
│   └── Daily Oathgate.md    # daily check-in note
├── Voice/                   # Apple Voice Memos transcribed on demand
├── Archive/                 # completed / inactive areas & projects
│   ├── Areas/
│   └── Projects/
```

## Workflow

- **Daily capture**: `Daily/YYYY-MM-DD.md` — quick notes, tasks, ideas throughout the day
- **Weekly review**: see `[[Agents/daily-review]]` — triage unprocessed daily notes into the right vault locations; run on Sundays
- **Daily note (legacy)**: `Life in Flow/Daily Oathgate.md`
- **Weekly planning**: linked from `Home.md` → `[[This Week]]`
- **Task tracking**: per-project `tasks/` folders (Obsidian Bases); some boards use `- [ ]` inline tasks
- **Committing**: unless the user explicitly says otherwise earlier in the conversation, commit and push note changes after completing them, unless they are clearly part of an incomplete batch. Use `git add` specific files; commit messages follow `Update YYYY-MM-DD` convention (see recent commits)
- **Archiving**: move inactive projects/areas into `Archive/` rather than deleting

### Project Notes (`Notes/` subfolder)

Some projects (e.g. `Projects/ZazenCodes/Notes/`) keep a flat log of dated, one-off notes — calls, decisions, admin actions, reference/compliance write-ups — that don't belong on a kanban board and aren't daily capture. Use the template `[[Agents/Templates/Project Note]]` when creating one.

- **Filename:** `YYYY-MM-DD - Title Case Description.md`, dated to when the note was created (not the event, if they differ).
- **Frontmatter:** `category: <slug>`. Reuse an existing category where it fits rather than inventing a new one. Categories in use: `meetings` (calls/conversations with people), `content-admin` (video/content platform admin, compliance, disclosures), `business-admin` (accounts, legal, business admin).
- **Body:** starts with an `# H1` title (can differ slightly from the filename), then a `## Summary`, then whatever sections fit the note (`Details`, `Follow-ups`, `Source / evidence`, `Important email excerpts`, etc. — see existing notes in the folder for examples).

## Google Cloud Backup

- The entire vault, including dotfiles, git metadata, and attachments ignored by git, is backed up to `gs://your-vault-bucket` in project `your-gcp-project-id`.
- Run `Agents/scripts/sync_vault_gcs.sh push --dry-run` to preview an upload, then `Agents/scripts/sync_vault_gcs.sh push` to back up the vault.
- Run `Agents/scripts/sync_vault_gcs.sh pull --dry-run` to preview a restore, then `Agents/scripts/sync_vault_gcs.sh pull` to restore from GCS.
- Sync is additive/update-only by default. Use `--delete --yes` only when intentionally mirroring one side over the other, and always preview that operation with `--dry-run` first.
- Image, document, archive, audio, and video attachments are excluded from git by `.gitignore`; they remain included in the GCS backup.

## Agents/ Folder

`Agents/` contains machine-facing content — workflows, templates, indexes, and scripts. It is not human note content. Do not file personal notes here.

- `[[Agents/daily-review]]` — weekly triage workflow for daily notes

### Vault Agent (`pi-vault-agent/`)

An interactive terminal agent — the **Vault Steward** — that lives in this vault
and can read, edit, create, and reorganize notes by conversation. It's built on
[Pi](https://pi.dev) (`@earendil-works/pi-coding-agent`), scoped to this repo.

- **Launch:** run `Agents/pi-vault-agent/launch.sh` from the vault root
  (`Agents/pi-vault-agent/launch.sh -c` resumes the last session). See
  `[[Agents/pi-vault-agent/README]]`.
- **How it's scoped:** it runs `pi` from the vault root (so `AGENTS.md` loads as
  context) with `Agents/pi-vault-agent/APPEND_SYSTEM.md` appended as a persona
  that enforces the vault's hard rules and Obsidian conventions. Global Pi
  settings are untouched — config is passed per-launch.
- **Model:** defaults to `openai` / `gpt-5.5`; override per launch with
  `VAULT_AGENT_PROVIDER` / `VAULT_AGENT_MODEL` env vars.

### Scripts

`Agents/scripts/` holds vault maintenance and automation scripts.

| Script | Purpose |
|---|---|
| `sync_vault_gcs.sh` | Push/pull the whole vault to the GCS backup bucket |
| `sync-skills.sh` | Symlink each `Agents/skills/<name>/` into the project-level `./.claude/skills/` and `./.agents/skills/` registries (run after adding a skill) |
| `[[Agents/scripts/voice-memo-ingest/README\|voice-memo-ingest]]` | On-demand script: transcribes new Apple Voice Memos (mlx-whisper) into top-level `Voice/`. Dedup is via the plain-text ledger `Voice/ingested.txt` (one source filename per line), no DB. **Requires Full Disk Access** — see its README. |

**Running voice-memo-ingest on demand:** When the user asks to "ingest / transcribe / pull in my voice memos" (or similar), run
`Agents/scripts/voice-memo-ingest/ingest_voice_memos.py` — do a `--dry-run` first to preview, then run for real. New notes land in `Voice/`.
By default it only inspects the 20 most recent recordings (fast, bounded); pass `--all` for a full-history backfill/repair sweep.
Only read that script's `README.md` when you need options, the Full Disk Access setup, or troubleshooting — don't load it for a routine run.

### Adding a New Skill

Skills live in `Agents/skills/<skill-name>/SKILL.md` and are symlinked into the **project-level** registries where agent runtimes look for them: `./.claude/skills/` (Claude Code) and `./.agents/skills/` (other runtimes). Use `[[Agents/skills/daily-note-review/SKILL.md]]` as the reference example.

**Steps to create a new skill:**

1. Create the skill folder and file:
   ```
   Agents/skills/<skill-name>/
   └── SKILL.md
   ```

2. Write `SKILL.md` with a YAML frontmatter header followed by the instructions:
   ```markdown
   ---
   name: skill-name
   description: One-sentence description. Include trigger phrases so the agent knows when to invoke it.
   ---

   # Skill Title

   ... instructions ...
   ```

3. Run the sync script — it (re)creates one relative folder symlink per skill in
   both `./.claude/skills/` and `./.agents/skills/`, and prunes stale links:
   ```bash
   Agents/scripts/sync-skills.sh
   ```

4. Add an entry to the **Existing skills** table below.

The vault is the source of truth. The symlinks are relative and live inside the
repo, so they travel with the vault (git, GCS backup, clones) and edits to
`Agents/skills/<skill-name>/SKILL.md` are picked up immediately. Any agent that
adds a new skill folder **must** run `Agents/scripts/sync-skills.sh` so the
project-level registries stay in sync — never hand-create the symlinks.

**Existing skills:**

| Skill | Description |
|---|---|
| `[[Agents/skills/daily-note-review/SKILL.md\|daily-note-review]]` | Triage unprocessed daily notes into vault locations |

### References

`Agents/references/` holds canonical examples and deep-context docs. Pull these in only when the task specifically requires them — don't load them by default.

| Reference | When to load |
|---|---|
| `[[Agents/references/Kanban Demo Board/Demo Board.base\|Kanban Demo Board]]` | Working with `.base` kanban boards — shows the exact `.base` schema, task frontmatter fields (`status`, `kanban_order`, `tags`), and folder structure a board expects |

## Notes on Search

When the user asks for a specific note (e.g. "my flow state note"), don't guess a location from the topic name alone — folder names don't always match the term the user uses (e.g. "flow state" lives in `Areas/Performance/Flow State/`, not `Life in Flow/`). First run a vault-wide filename search (e.g. `find . -iname "*<term>*"`) to find all candidates, then pick the right one using the Areas subfolder map above and the order below.

When the user asks for something more general, check in this order:
1. `Home.md` for navigation links
2. `Areas/<domain>/` for ongoing reference material
3. `Projects/` for active work notes
4. `Archive/` only if the user asks about past/inactive items
