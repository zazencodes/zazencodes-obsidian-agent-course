# Daily Notes Review Workflow

## Purpose

Triage unprocessed daily notes into the right places in the vault. Run on-demand or on a schedule (Sundays work well as part of a weekly reset). Safe to run multiple times — already-processed notes are skipped.

## Frontmatter Schema

Every daily note carries:

```yaml
---
review_status: unprocessed   # → processed once reviewed
reviewed_on:                  # → YYYY-MM-DD set by the agent
---
```

The template at `[[Agents/Templates/Daily Note]]` stamps this into every new daily note automatically.

## How to Run

Tell Claude: **"Run the daily notes review"** — or invoke this file as context. The agent will:

1. Find all `Daily/YYYY-MM-DD.md` notes where `review_status: unprocessed`
2. Read each note and triage its content (see Triage Logic below)
3. Set `review_status: processed` and `reviewed_on: <today>` on the note
4. Produce a brief summary of what was filed / what needs attention

## Triage Logic

For each item or block in a daily note, route it as follows:

| Content type | Where it goes |
|---|---|
| Task / todo tied to a project | Append to `Projects/<project>/tasks/<task>.md` or create a new task note |
| Task / todo (personal, no clear project) | Append to relevant `Areas/<domain>/` note or create a new one |
| Reference material (link, resource, tool) | Append to relevant `Areas/<domain>/` note |
| Idea for a YouTube video / content | Append to `Projects/ZazenCodes/Video Board/` or create a task note |
| Business idea or strategy thought | Append to `Projects/ZazenCodes/Business Board/` |
| Reflection / journal content | Leave in the daily note as-is (do not move) |
| Something that doesn't fit anywhere obvious | Leave in place and flag it in the review summary for the user to decide |

**When in doubt, leave it in the daily note and flag it.** Do not create new top-level structure without explicit user instruction.

## Routing Map (Key Areas)

```
Areas/
├── Admin/            → personal admin, accounts, paperwork
├── Business/         → business ideas outside ZazenCodes
├── Culture/          → books, film, art, recommendations
├── Exercise/         → fitness, training
├── Family/           → family notes
├── Food & Drink/     → recipes, restaurants
├── Health & Body/    → health, supplements, medical
├── Investing/        → finances, investing
├── Japanese Language/→ language learning
├── Mindfulness/      → meditation, reflection, wellbeing
├── Music/            → music notes
├── Network/          → contacts, relationships
├── Performance/      → productivity, deep work
├── Shop/             → things to buy
├── Skill/            → skills to learn
├── Social/           → social life, events
├── Software/         → software tools, dev notes
└── Travel/           → trip planning, travel notes

Projects/
├── ZazenCodes/       → YouTube, newsletter, courses, business
│   ├── Video Board/
│   └── Business Board/
└── Emanator/         → AI / agent work
```

## Notes for the Agent

- Use the `obsidian` CLI to read and edit files.
- When appending to an existing note, add content under a relevant heading. If no heading fits, append at the end.
- Always confirm with the user before creating new notes or new folders outside the existing structure.
- The `reviewed_on` field should be set to today's date in `YYYY-MM-DD` format.
- Produce a concise summary at the end: bullet list of what was filed and any flagged items requiring user input.
