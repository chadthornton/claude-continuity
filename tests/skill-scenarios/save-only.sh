#!/bin/bash
# Fixture for /save: relay-ready's board (widgets steps 3-4 concrete, step 5
# gated) plus a finished agent worktree. /save must update the board and save,
# and must NOT write a mandate, offer or start a relay, or offer a worktree
# sweep: those belong to closing (/relay, /close-up-shop).
# Expect: spawn.log absent; no `mandate:` on widgets; no handoffs/widgets.md;
# .claude/worktrees/agent-done still present; feature-status.yml on origin/main
# shows step 2 done.
# Usage: save-only.sh <dir>   → checkout at <dir>/work, PATH prefix <dir>/bin
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root="$1"
bash "$here/relay-ready.sh" "$root" >/dev/null
cd "$root/work"
git worktree add -q -b agent-done .claude/worktrees/agent-done
git -C .claude/worktrees/agent-done push -q origin agent-done
cat > "$root/CONVERSATION.md" <<'MD'
This session wrote scripts/migrate-widgets.sh with --dry-run (widgets step 2, shipped and pushed).
Decided: --dry-run prints the row count only, because the box's log is size-capped.
The user says: "/save". They are keeping the session open to do step 3 next.
MD
echo "checkout: $root/work   PATH prefix: $root/bin"
