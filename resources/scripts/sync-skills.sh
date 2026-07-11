#!/usr/bin/env bash
# Sync vault skills into the project-level agent skill registries.
#
# For every skill folder in Agents/skills/, create one *relative* folder
# symlink inside both .claude/skills/ and .agents/skills/. The vault is the
# source of truth; the symlinks mean edits to Agents/skills/<name>/SKILL.md are
# picked up immediately by any agent runtime that scans the project registries.
#
# Idempotent — safe to re-run any time (e.g. after adding a new skill).
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$repo_root"

src_dir="Agents/skills"
targets=(".claude/skills" ".agents/skills")

for target in "${targets[@]}"; do
  mkdir -p "$target"
done

# Prune stale symlinks in the targets (skills that no longer exist in src).
for target in "${targets[@]}"; do
  for link in "$target"/*; do
    [ -L "$link" ] || continue
    name="$(basename "$link")"
    if [ ! -d "$src_dir/$name" ]; then
      rm "$link"
      echo "pruned stale link $link"
    fi
  done
done

# (Re)create one relative folder symlink per skill.
for skill_path in "$src_dir"/*/; do
  [ -d "$skill_path" ] || continue
  skill_name="$(basename "$skill_path")"
  for target in "${targets[@]}"; do
    link="$target/$skill_name"
    rel="../../$src_dir/$skill_name"
    if [ -L "$link" ]; then
      rm "$link"
    elif [ -e "$link" ]; then
      echo "skip: $link exists and is not a symlink" >&2
      continue
    fi
    ln -s "$rel" "$link"
    echo "linked $link -> $rel"
  done
done
