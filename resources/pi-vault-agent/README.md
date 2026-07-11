# Vault Steward (Pi vault agent)

An interactive terminal agent that lives inside this Obsidian vault. It knows the
vault's structure and conventions and can read, edit, create, and reorganize
notes on your behalf — a "second brain" you can talk to.

It's built on [**Pi**](https://pi.dev) (`@earendil-works/pi-coding-agent`), an
open-source terminal coding-agent harness, scoped to this repository.

## Launch it

From the vault root:

```bash
Agents/pi-vault-agent/launch.sh                 # interactive chat about your vault
Agents/pi-vault-agent/launch.sh "Capture: buy espresso beans, add to the Shop list"
Agents/pi-vault-agent/launch.sh -c              # continue the previous session
Agents/pi-vault-agent/launch.sh -r              # pick a past session to resume
```

Type your message, hit enter, and talk to it like a notes assistant. Ask it to
find things, capture ideas into the right note, tidy links, draft a project note,
run the weekly review, etc. Press `Ctrl+C` twice (or `/exit`) to quit.

## What makes it "the vault agent"

- **Runs from the vault root**, so Pi auto-discovers `AGENTS.md` (the full vault
  map, folder conventions, and workflows) and loads it as context.
- **Uses only bundled vault-agent skills**. `launch.sh` starts Pi with
  `--no-skills --skill Agents/pi-vault-agent/skills`, so global skills from
  `~/.pi/agent/skills` and `~/.agents/skills` are not inherited.
- **A persona system prompt** — [`APPEND_SYSTEM.md`](./APPEND_SYSTEM.md) — turns
  it into the "Vault Steward": it enforces the vault's hard rules (never delete
  without asking, prefer editing over creating, archive don't delete, don't
  commit/push unless asked) and Obsidian conventions (`[[wikilinks]]`, Title Case
  filenames, `- [ ]` tasks, frontmatter).
- **Real file access** — Pi's built-in read / edit / write / bash tools operate
  directly on your notes.

## How it's wired

```
Agents/pi-vault-agent/
├── launch.sh                   # entry point; runs `pi` from the vault root
├── APPEND_SYSTEM.md            # Vault Steward persona + guardrails
├── skills/                     # bundled local skills loaded by this agent only
│   ├── json-canvas/
│   ├── obsidian-bases/
│   ├── obsidian-cli/
│   └── obsidian-markdown/
└── README.md                   # this file
```

`launch.sh` invokes:

```bash
pi --provider openai \
   --model gpt-5.5 \
   --append-system-prompt Agents/pi-vault-agent/APPEND_SYSTEM.md \
   --no-skills \
   --skill Agents/pi-vault-agent/skills \
   --name "Vault Steward"
```

Nothing is written to a `.pi/` project folder and **your global Pi settings are
untouched** — the model, persona, and local skill set are passed explicitly on
each launch, so this agent's config can't leak into your other Pi usage and your
global skills can't leak into the vault agent. The launcher rejects extra
`--skill` arguments so ad-hoc global skill paths cannot be added accidentally.

## Configuration

- **Model / provider** default to `openai` / `gpt-5.5`. Override per launch
  without editing anything:

  ```bash
  VAULT_AGENT_PROVIDER=anthropic VAULT_AGENT_MODEL=claude-sonnet-4-5 Agents/pi-vault-agent/launch.sh
  ```

  Or change the defaults at the top of [`launch.sh`](./launch.sh).
- **Persona / rules:** edit [`APPEND_SYSTEM.md`](./APPEND_SYSTEM.md). Changes take
  effect on the next launch.
- **Sessions** are stored by Pi under `~/.pi/agent/sessions/` (keyed to the vault
  path), so chat history stays out of the vault's git history.

## Requirements

- The `pi` CLI on your `PATH`:
  `npm install -g --ignore-scripts @earendil-works/pi-coding-agent`
- Auth for the chosen provider. `openai` uses your `OPENAI_API_KEY` env var;
  other providers use their usual env vars (e.g. `ANTHROPIC_API_KEY`) or Pi's
  `auth.json`.
