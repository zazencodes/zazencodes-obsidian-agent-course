# Obsidian Agent Setup — Course Resources

Companion resources for the **Obsidian Agent Setup** course by
[ZazenCodes](https://www.youtube.com/@ZazenCodes) — Alex's complete system for
building a second brain in [Obsidian](https://obsidian.md) that **coding agents**
(Claude Code, Codex, and friends) can actually navigate, edit, and automate.

The course walks through the whole setup: migrating off Notion, structuring the
vault, making agent edits safe with git, writing an `AGENTS.md`, adding agent
skills, and wiring up automations that file your daily notes and voice memos for
you — plus remote agent integrations so you can capture notes from your phone.

## Get the course

- **Skool — ZazenCodes Agentic Coding Club (Premium):** included with membership,
  alongside the full course library and weekly code-with-me sessions —
  <https://www.skool.com/zazencodes-agentic-coding-club-7823>
- **One-time purchase:** <https://zazencodes.com>

Premium on Skool is the best deal: it bundles this course with everything else
and the live sessions.

## What's in here

Everything under [`resources/`](./resources) is pulled straight from Alex's real
production vault and referenced throughout the course.

| Resource | What it is | Lesson |
|---|---|---|
| [`resources/AGENTS.md`](./resources/AGENTS.md) | The vault's agent context file | 5.1 |
| [`resources/obsidian-vault-gitignore.txt`](./resources/obsidian-vault-gitignore.txt) | `.gitignore` for an Obsidian vault repo | 4.1 |
| [`resources/zazencodes-style-settings.json`](./resources/zazencodes-style-settings.json) | Style Settings plugin config (theme) | 3.2 |
| [`resources/scripts/sync_vault_gcs.sh`](./resources/scripts/sync_vault_gcs.sh) | Back the vault up to Google Cloud Storage | 4.4 |
| [`resources/scripts/sync-skills.sh`](./resources/scripts/sync-skills.sh) | Symlink agent skills into the vault | 5.4 |
| [`resources/skills/daily-note-review/`](./resources/skills/daily-note-review) + [`resources/daily-review.md`](./resources/daily-review.md) | Daily-note ingestion skill | 6.1 |
| [`resources/voice-memo-ingest/`](./resources/voice-memo-ingest) + [`resources/pyproject.toml`](./resources/pyproject.toml) | Voice-memo → transcript → vault pipeline and Python dependencies | 6.2 |
| [`resources/pi-vault-agent/`](./resources/pi-vault-agent) | The Vault Steward launch script + persona/skills | 8.1 |

## License

Resources are released under the [MIT License](./LICENSE). Use them, adapt them,
build your own second brain.
