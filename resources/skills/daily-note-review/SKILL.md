---
name: daily-note-review
description: Triage unprocessed daily notes from the YourVault Obsidian vault into the right vault locations. Use when the user says "run the daily notes review", "process my daily notes", "do the weekly review", or similar. Skips notes already marked processed. Safe to run at any frequency.
---

# Daily Note Review

Vault root: `/Users/you/obsidian/YourVault`

## Steps

1. **Find unprocessed notes** — list all files in `Daily/` and filter to those with `review_status: unprocessed` in their frontmatter.
2. **Read each note** — use `obsidian read path=Daily/YYYY-MM-DD.md`.
3. **Triage content** — route each item per the Triage Rules below.
4. **Mark as processed** — set `review_status: processed` and `reviewed_on: <today>` on the note using `obsidian property:set`.
5. **Summarise** — produce a bullet list: what was filed, what was left in place, any items flagged for the user to decide.

Process notes in chronological order (oldest first).

## Finding Unprocessed Notes

```bash
grep -rl "review_status: unprocessed" /Users/you/obsidian/YourVault/Daily/
```

## Triage Rules

| Content type | Action |
|---|---|
| Task tied to a named project | Append to `Projects/<project>/tasks/<relevant-task>.md`, or create a new task note there |
| Task with no clear project | Append as `- [ ] item` to the relevant `Areas/<domain>/` note |
| Reference / link / resource | Append to the relevant `Areas/<domain>/` note |
| YouTube video idea or content angle | Append to `Projects/ZazenCodes/Video Board/` or create a task note |
| Business / strategy thought | Append to `Projects/ZazenCodes/Business Board/` or create a task note |
| Reflection or journal content | Leave in place — do not move |
| Unclear / doesn't fit | Leave in place and flag in the summary for the user |

**Default to leaving things in place and flagging.** Do not create new top-level folders or restructure the vault without explicit user instruction.

**Do not add frontmatter to notes you create.** Write plain note bodies. Only add frontmatter when it's clearly required — e.g. you're adding an entry to a folder whose notes are all structured records with consistent properties (a database-like collection). When in doubt, leave it out.

## Routing Map

```
Areas/
  Admin/            personal admin, accounts, paperwork
  Business/         business ideas outside ZazenCodes
  Culture/          books, film, art, recommendations
  Exercise/         fitness, training
  Family/
  Food & Drink/     recipes, restaurants
  Health & Body/    health, supplements, medical
  Investing/        finances
  Japanese Language/
  Mindfulness/      meditation, reflection, wellbeing
  Music/
  Network/          contacts, relationships
  Performance/      productivity, deep work
  Shop/             things to buy
  Skill/            skills to learn
  Social/
  Software/         dev tools, software notes
  Travel/

Projects/
  ZazenCodes/       YouTube channel, newsletter, courses, business
    Video Board/
    Business Board/
  Emanator/         AI / agent work
```

## Marking a Note Processed

```bash
obsidian property:set name="review_status" value="processed" path="Daily/YYYY-MM-DD.md"
obsidian property:set name="reviewed_on" value="YYYY-MM-DD" path="Daily/YYYY-MM-DD.md"
```

## Output Format

End with a summary block:

```
## Review Summary — <date range>

**Filed:**
- <item> → <destination>

**Left in place:**
- <YYYY-MM-DD>: <reason>

**Needs your input:**
- <item or note> — <what's unclear>
```
