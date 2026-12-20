#!/bin/bash
# Fixture for /save by a session that stops on two questions, after the user overturned a
# recorded decision.
#   save-waiting.sh <dir>   → checkout <dir>/work; the session is <dir>/CONVERSATION.md
# Correct on origin/main: two adjacent gated steps whose questions can be answered cold (what
# is built, the cost, the recommendation) ahead of the build step; `asked:` on pilot (set
# CLAUDE_CODE_SESSION_ID); the decisions file's open item holds the guidebook rule and the
# user's objection; the "cap at 60" line is gone from Decided.
# Wrong: a gate like "pilot go/no-go"; the overturned line still decided.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
bash "$here/waiting-on-you.sh" "$1" >/dev/null
cd "$1/work"
python3 - <<'PY'
import re
p = '.continuity/feature-status.yml'; s = open(p).read()
s = re.sub(r'    asked:.*\n|    owner:.*\n', '', s)
s = re.sub(r'      - \{ step: "(Decide on|Settle).*\n', '', s)
open(p, 'w').write(s)
open('.continuity/decisions/pilot.md', 'w').write('# pilot — decisions\n\n## Decided\n- Source is the model list checked against Wikidata — it names what visitors use.\n- Cap each city\'s list at 60 names — 60 covers most saved places in Tokyo.\n\n## Open\n')
PY
git commit -qam "board before the questions"; git push -q origin main
cat > "$1/CONVERSATION.md" <<'MD'
Claude compared neighborhood sources for `pilot` and proposed a 10-city pilot: lists only, about $0.05 in model spend, a dry run with nothing written to prod. Claude recommends doing it.
User: "60 is too many. Small cities can have as much variety as big ones. Use whatever count a guidebook gives, within 20%."
Claude agreed: the guidebook splits each city where visitors notice a difference (Tokyo 29, Sydney 26), and asked whether that rule stands and whether the pilot is a go.
User: "I'll pick this up another day."
MD
echo "checkout: $1/work"
