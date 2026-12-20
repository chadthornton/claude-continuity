<purpose>
Claude Code plugin for lightweight cross-session continuity. Maintains feature status, decision rationale, and open questions across sessions without heavyweight infrastructure.
</purpose>

<architecture>
## Plugin Structure

- `plugin.json` — manifest with hook registrations
- `lib/continuity-commits.sh` — the shared rules for which commits are continuity state (landed/sync/merge/mixed/pending), the default-branch lookup and the stale count; sourced by continuity-save, continuity-state, away and both hooks. Change the rules here, nowhere else.
- `lib/continuity-board.sh` — the one reader and writer of feature-status.yml's layout (row summary, one row, step and claim counts, gotchas; set a setting or field, replace areas, add a row); sourced by continuity-state, continuity-audit and continuity-review-apply. Anything else that needs a row, a count or an edit calls it.
- `lib/continuity-audit` — JSON facts about a board for the board review (row counts and flags, gated steps, milestone claims, areas and sizes, PR states, decisions sizes, gotcha ages, secret-looking strings, stray files). Read-only; needs jq. The review reads this, never the board files.
- `lib/continuity-map` (+ `continuity-map.jq`) — one JSON snapshot across every board under ~/Projects for the coverage map page: rows with folded state and kind, live worktrees and subagents, weekly board commits and session activity; runs the audit per board (PR lookups off) and wt:status --all once. Read-only. `--publish-dir` stages `continuity-map.html` (the page) with `map.json` for publish_files
- `lib/continuity-kind-backfill` — proposes `kind` for rows without one across every board (dry run; `--apply` writes and runs continuity-save per project); a cb_facts check refuses edits that change more than kind/inferred
- `lib/continuity-review-pack` — everything a reviewing Claude reads in one file (audit, moved initiatives in full with their open decisions, quiet ones as a line, gotchas, code commits and merged PRs in the window; `--full` adds the product document and every initiative); no model call
- `lib/continuity-review-check` — is a reviewer's JSON well formed (fields, sizes, proposal kinds, the chore rule; with the audit, real rows and no gated step as a chore)
- `lib/continuity-review-seed` — merges the audit and a checked review into the one document the page reads (`review/current`); `judged` names every field that is Claude's
- `skills/continuity-review/page.html` — the review page: Live, areas and initiatives, wind-down, chores, a checkout bar with capacity lanes; your corrections go to `overrides/<row>`, the round to `round/current`
- `skills/continuity-review/SKILL.md` — `/continuity-review`: audit, pack, reviewer (routine: one call; full: an agent), seed, publish or refresh the page; on "go" apply the round and start the sessions
- `lib/continuity-review-oneshot` — a routine review as one tool-free `claude -p` call with the brief as system prompt; checks the answer, one retry
- `lib/continuity-review-apply` — writes a confirmed round onto the board (corrections, a full review's areas and sizes, last review date, starters); `--url-only` records the page URL; idempotent
- `skills/continuity-review/reviewer.md` — the brief a reviewing Claude follows (routine and full modes) and the JSON it writes; reads the product document only through `settings.product_doc`
- `lib/continuity-release` — `<version>` releases origin/main and puts it live; `--rollback <tag>` puts an earlier release back. Sessions load the plugin from the runtime clone `~/.claude/plugin-src/claude-continuity` (the `claude-continuity-local` marketplace points there), never from a dev checkout; this script is the only thing that moves it. This repo is private (claude-continuity-dev); the public github.com/chadthornton/claude-continuity is a stripped, scanned copy that the script syncs with `repo-publish --ref v<version> --sync` (Chad's claude-config), never pushed to directly
- `hooks/session-start.sh` — init hint; flags continuity commits stranded on local branches
- `hooks/session-end.sh` — writes `.continuity/last-activity.txt` on session exit; clears the session's context-meter files
- `hooks/worktree-remove.sh` — blocks worktree removal that would lose `.continuity/` edits
- `hooks/pre-compact.sh` — backs up transcript JSONL before compaction
- `hooks/context-pressure.sh` — one notice at 60% of the context window (again only after a compaction), sending the agent to /close-up-shop (or /save + /relay); reads `~/.claude/state/continuity-context/<session_id>.json`, which a status line command writes (hooks get no context figures)
- `skills/startup/SKILL.md` — session triage: dashboard + mode/area pick + focused brief
- `skills/startup/continuity-state` — all state startup reads in one allowlistable call; `show <path>` reads a .continuity file from the same source; a board over 16 KB is summarised and `row <name>` / `gotchas` read the rest; its `waiting` section pairs each stamped question with the session that asked it (running, ended, reopenable), and `late <name>` prints what was said there after its last save
- `skills/save/SKILL.md` — `/save`: update status + decisions + handoff, then continuity-save; any time, never implies the session ended (`/save quick` = checkpoint)
- `skills/relay/SKILL.md` — `/relay`: mandate, relay to new agents, worktree sweep; the closing half (`/close-up-shop` runs `/save` then this)
- `skills/relay/continuity-relay` — names, owners, `continuity-save --land`, then `agent-spawn <name> --prompt "/startup"`; takes back owners that didn't start
- `skills/wrap-up/SKILL.md` — alias for `/save`; the folder keeps `continuity-save` and `worktree-sweep`, which every caller uses by this path
- `skills/wrap-up/continuity-save` — commits only `.continuity/`; opt-in (or `--land`) lands it on origin/<default> without shipping code; first gives kindless rows an inferred `kind` via continuity-kind-backfill (best-effort, not under --resolve) and keeps the `asked` stamp on the saved feature while its next step is gated
- `skills/away/` — `/away`: hand this session's task to a cloud session (`away launch|park|land` script)
- `skills/back/SKILL.md` — `/back`: park the cloud session, fast-forward its commits, brief
- `commands/continuity-init.md` — scaffold `.continuity/` in a new project
- `templates/` — starter files for new projects
- `docs/` — design brief, proposal, and conversation history

## Per-Project Files (in .continuity/)

- `feature-status.yml` — machine-readable dashboard (~20 lines)
- `decisions/{feature}.md` — decided + open items per feature (~30 lines each)
- `last-activity.txt` — auto-written by SessionEnd hook (transient)
- `handoffs/{feature}.md` — one per feature, only while it's mid-stream or relayed (older boards: a single `handoff.md`)
- `away.md` — `/away`'s brief to a cloud session; rides on the feature branch only, never landed

Durability: `.continuity/` is tracked in git and is only shared once it reaches `origin/<default>`. Scenario tests for `continuity-save` and the hooks should build a bare remote + clone + worktree and assert that code never reaches the default branch.
</architecture>

<rules>
<rule name="context-budget">
The startup skill runs as a subagent. The main session should receive a ~500 token brief, not the full continuity state. Only load what's relevant to the chosen work.
</rule>

<rule name="decisions-need-rationale">
Every "Decided" entry must include *why*, not just *what*. One sentence of rationale is enough. "Use WKWebView" is insufficient. "Use WKWebView — NSView subclass, fits existing SplitNode tree" is good.
</rule>

<rule name="prune-over-accumulate">
Decision files should stay under ~30 lines. Old decided items that are absorbed into the codebase get pruned during wrap-up. Append-only logs are an anti-pattern.
</rule>

<rule name="light-ceremonies">
Startup and wrap-up should each take < 1 minute of user time. If either feels heavy, it's doing too much.
</rule>

<rule name="changelog">
When adding or modifying a plugin feature (skills, hooks, commands, templates), add an entry to `CHANGELOG.md` under an `## [Unreleased]` section at the top. Use Keep a Changelog format (Added/Changed/Fixed/Removed). One line per change — describe the *what* and *why*. Version numbers and dates get filled in at release time.
</rule>
</rules>
