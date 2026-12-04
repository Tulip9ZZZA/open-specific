#!/usr/bin/env bash
set -euo pipefail

# Universal SpecificCut installer: links the skill into the skill directory
# of every AI coding agent harness. Symlinks by default (a `git pull` keeps
# installs fresh), falling back to a copy when symlinks are unavailable.

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILL_SRC="$REPO/skills/specific-cut"

usage() {
  cat <<'EOF'
SpecificCut installer

Usage: ./scripts/install.sh [target ...]

Targets (default: --all):
  --all          every harness below
  --claude       Claude Code         (~/.claude/skills)
  --cursor       Cursor              (~/.cursor/skills)
  --antigravity  Google Antigravity  (~/.gemini/antigravity/skills)
  --opencode     OpenCode            (~/.agents/skills)
  --codex        Codex CLI           (~/.codex/skills)
  --help         show this help
EOF
}

DEST_PAIRS=(
  "claude:$HOME/.claude/skills"
  "cursor:$HOME/.cursor/skills"
  "antigravity:$HOME/.gemini/antigravity/skills"
  "opencode:$HOME/.agents/skills"
  "codex:$HOME/.codex/skills"
)

selected=""
while [ $# -gt 0 ]; do
  case "$1" in
    --all) selected="all" ;;
    --claude|--cursor|--antigravity|--opencode|--codex)
      selected="$selected ${1#--}" ;;
    --help|-h) usage; exit 0 ;;
    *) echo "unknown option: $1" >&2; usage >&2; exit 1 ;;
  esac
  shift
done

[ -f "$SKILL_SRC/SKILL.md" ] || { echo "error: $SKILL_SRC/SKILL.md missing" >&2; exit 1; }

install_into() {
  local dest="$1"
  # A dest that is itself a symlink into this repo would push per-skill
  # links back into the working copy; bail out instead of polluting it.
  if [ -L "$dest" ]; then
    local resolved
    resolved="$(readlink -f "$dest")"
    case "$resolved" in
      "$REPO"|"$REPO"/*)
        echo "error: $dest is a symlink into this repo ($resolved)." >&2
        echo "Remove it (rm \"$dest\") and re-run; the script will recreate it as a real dir." >&2
        exit 1
        ;;
    esac
  fi

  mkdir -p "$dest"
  local target="$dest/specific-cut"
  if [ -e "$target" ] && [ ! -L "$target" ]; then
    rm -rf "$target"
  fi
  if ln -sfn "$SKILL_SRC" "$target" 2>/dev/null && [ "$(readlink "$target")" = "$SKILL_SRC" ]; then
    echo "linked  specific-cut -> $SKILL_SRC ($dest)"
  else
    rm -rf "$target"
    cp -R "$SKILL_SRC" "$target"
    echo "copied  specific-cut -> $target ($dest, symlinks unavailable)"
  fi
}

for pair in "${DEST_PAIRS[@]}"; do
  name="${pair%%:*}"
  dest="${pair#*:}"
  if [ "$selected" = "all" ] || [[ " $selected " == *" $name "* ]]; then
    install_into "$dest"
  fi
done

echo "done. Restart your agent so it re-scans its skill directory."
