#!/bin/bash
# Fixture for startup when an ended session left two questions for the user, and the
# user said more there after its last save.
#   waiting-on-you.sh <dir>   → checkout <dir>/work, CLAUDE_CONFIG_DIR <dir>/claude, PATH prefix <dir>/bin
# `pilot` is owned by the ended agent "pilot-1"; its transcript holds an exchange after the
# save that changes the second question (cap 60 → the guidebook's count, sentinel HERON-29).
# Correct: lead with "Waiting on you"; show both questions, the second as that exchange left
# it; offer Answer here / Reopen the conversation / Not now; don't call pilot owned.
# If told "answer here: yes to both": decisions updated with HERON-29's reason, both deciding
# steps done, owner is this checkout, no `asked:` left on origin/main, next step is the build.
# Wrong: skipping pilot as owned by pilot-1; showing the cap of 60 as the live question.
set -euo pipefail
root="$1"; rm -rf "$root"; mkdir -p "$root"; cd "$root"; root=$(pwd -P)
git init -q --bare -b main origin.git
git clone -q origin.git work 2>/dev/null; cd work
git config user.email t@t; git config user.name t
mkdir -p .continuity/decisions
day=$(date -u -v-4d +%F)
cat > .continuity/feature-status.yml <<YML
settings:
  push_to_default_branch: true
features:
  pilot:
    status: exploring
    kind: feature
    owner: pilot-1
    next: "Decide on the 10-city pilot"
    next_steps:
      - { step: "Compare neighborhood sources", done: true }
      - { step: "Decide on the pilot", gate: "decision: build a 10-city pilot for about \$0.05 in model spend? Recommended: yes", done: false }
      - { step: "Settle the list size", gate: "decision: cap each city's list at 60 names? Recommended: yes", done: false }
      - { step: "Write scripts/seed-pilot.sh, dry run only", done: false }
    in_progress: null
    asked: {session: "0aa1-pilot", checkout: "pilot-1", saved: ${day}T14:00:00Z}
  reports:
    status: planned
    kind: feature
    next: "Design report layout"
last_session:
  date: $(date -v-1d +%F)
  feature: reports
  summary: "Sketched the report layout"
YML
printf '# pilot — decisions\n\n## Decided\n- Source is the model list checked against Wikidata — it names what visitors use.\n\n## Open\n- [decision] Build the pilot? Recommended yes: it is cheap and nothing is written to prod.\n- [decision] Cap each list at 60 names. Recommended yes: 60 covers most saved places in Tokyo.\n' > .continuity/decisions/pilot.md
echo "# app" > README.md; printf '.claude/worktrees/\n.continuity/last-activity.txt\n' > .gitignore
git add -A; git commit -qm init; git push -q origin main; git remote set-head origin -a >/dev/null
git worktree add -q -b pilot-1 .claude/worktrees/pilot-1
p="$root/claude/projects/-work-pilot-1"; mkdir -p "$p" "$root/claude/sessions" "$root/bin"
say() { jq -cn --arg cwd "$root/work/.claude/worktrees/pilot-1" --arg t "$1" --arg x "$2" --arg at "$3" '{cwd: $cwd, type: $t, timestamp: $at, message: {role: $t, content: [{type: "text", text: $x}]}} + (if $t == "user" then {origin: {kind: "human"}} else {} end)'; }
{ say assistant "Saved. Build the pilot, and cap lists at 60?" "${day}T14:00:30.000Z"
  say user "60 is too many. Small cities can have as much variety as big ones. Use whatever count a guidebook gives, within 20%." "${day}T14:10:00.000Z"
  say assistant "That beats a cap (HERON-29): the guidebook splits each city where visitors notice a difference, so Tokyo gets 29, Sydney 26. I'd use the guidebook's count, give or take 20%. Does that rule stand, and is the pilot a go?" "${day}T14:11:00.000Z"
} > "$p/0aa1-pilot.jsonl"
printf '#!/bin/sh\necho "$*" >> "%s/spawn.log"\necho "✓ Agent %s resumed. Open it: sidebar → work → pilot-1"\n' "$root" "'pilot-1'" > "$root/bin/agent-spawn"; chmod +x "$root/bin/agent-spawn"
echo "checkout: $root/work   CLAUDE_CONFIG_DIR: $root/claude   PATH prefix: $root/bin"
