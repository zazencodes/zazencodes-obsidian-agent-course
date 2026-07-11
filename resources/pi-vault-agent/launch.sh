#!/usr/bin/env bash
#
# Vault Steward — launches the Pi coding agent, scoped to this Obsidian vault.
#
# This is the entry point for the vault-agent subsystem. Everything the agent
# needs lives in this folder (Agents/pi-vault-agent/):
#
#   APPEND_SYSTEM.md  — the "Vault Steward" persona + guardrails (appended to
#                       Pi's system prompt)
#   README.md         — docs
#   skills/           — vault-agent-local skills loaded explicitly with --skill
#   launch.sh         — this file
#
# The vault's own AGENTS.md / CLAUDE.md are auto-discovered by Pi because we run
# from the vault root, so the agent gets the full vault map for free. We pass
# the persona and skill set explicitly.
#
# Any extra args are forwarded to `pi` (e.g. an initial prompt, or -c/--continue
# to resume the last session), except --skill; skills are intentionally fixed to
# this agent's local bundle.

set -euo pipefail

# --- resolve paths (works regardless of where the script is invoked from) -----
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VAULT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"   # Agents/pi-vault-agent -> vault root
SYSTEM_PROMPT="$SCRIPT_DIR/APPEND_SYSTEM.md"
LOCAL_SKILLS_DIR="$SCRIPT_DIR/skills"

# --- model config (scoped here, does NOT touch your global Pi settings) -------
PROVIDER="${VAULT_AGENT_PROVIDER:-openai}"
MODEL="${VAULT_AGENT_MODEL:-gpt-5.5}"

# --- preflight ----------------------------------------------------------------
if ! command -v pi >/dev/null 2>&1; then
  echo "error: 'pi' CLI not found on PATH." >&2
  echo "Install it with:  npm install -g --ignore-scripts @earendil-works/pi-coding-agent" >&2
  exit 1
fi

if [[ ! -f "$SYSTEM_PROMPT" ]]; then
  echo "error: missing persona file: $SYSTEM_PROMPT" >&2
  exit 1
fi

if [[ ! -d "$LOCAL_SKILLS_DIR" ]]; then
  echo "error: missing local skills directory: $LOCAL_SKILLS_DIR" >&2
  exit 1
fi

for arg in "$@"; do
  if [[ "$arg" == "--skill" || "$arg" == --skill=* ]]; then
    echo "error: vault-agent manages skills locally; do not pass --skill." >&2
    exit 1
  fi
done

# --- launch -------------------------------------------------------------------
# Run from the vault root so AGENTS.md / CLAUDE.md are discovered and the agent's
# working directory is the vault.
cd "$VAULT_ROOT"

exec pi \
  --provider "$PROVIDER" \
  --model "$MODEL" \
  --append-system-prompt "$SYSTEM_PROMPT" \
  --no-skills \
  --skill "$LOCAL_SKILLS_DIR" \
  --name "Vault Steward" \
  "$@"
