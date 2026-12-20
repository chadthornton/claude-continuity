# Changelog

## [Unreleased]

## [0.19.0] - 2026-12-20

### Added
- `/startup` opens with a "Waiting on you" block: the questions past sessions stopped on, with **Answer here**, **Reopen the conversation** (through `agent-spawn resume`, only when it would bring back that conversation) or **Not now**. It works on boards over 16 KB, where gates were invisible. Why: example-app's bake-off stopped on two decisions, and nothing led back to them.
- `continuity-state late <feature>`: what you and Claude said after that session's last save, read from its transcript. Why: the bake-off's board was five days behind the conversation; catching up on return costs nothing, where a reminder to save on every message would have added commits.
- `asked: {session, checkout, saved}`: continuity-save stamps a row whose next step is gated with the session that asked (the one that saved it last, or changed its question), and clears it after.
- `continuity-release` keeps the public copy current: with repo-publish installed it refuses up front unless repo-publish's dry run of origin/main is clean, then syncs the release tag (`--ref v<version> --sync`) right after the push and before going live; a failed sync exits 3 (`NOT PUBLISHED`, with the retry command) and leaves the release in place. A checkout of claude-continuity-dev requires repo-publish. Why: the public github.com/chadthornton/claude-continuity is now a stripped, scanned copy of the private claude-continuity-dev.

### Changed
- `/save` writes a gate's question so it can be answered cold, with a recommendation, and keeps the argument so far in the decisions file. "Park this" and "I'll pick this up another day" run it.

### Fixed
- `/startup` skipped a feature as owned by another agent even when that agent had stopped on a question and its session had ended.

## [0.18.0] - 2026-12-08

### Added
- `lib/continuity-release <version>` / `--rollback <tag>`: the one way to release. Refuses unless the checkout is clean at origin/main, every `tests/test_*.py` exits 0 and the three version strings agree; then bumps, tags, pushes, moves the runtime clone sessions load from (`~/.claude/plugin-src/claude-continuity`) to the tag, refreshes the plugin and checks the runtime and the cache both hold it. Why: sessions ran the dev checkout directly, so any merge or edit there went live unreleased.
- `tests/test_versions.py`: plugin.json, marketplace.json and the newest CHANGELOG release must name the same version.
- `continuity-save` gives rows without a `kind` an inferred one before committing (best-effort, never under `--resolve`, note after the status line), so every board fills in as its own session saves instead of waiting for an outside sweep that skips busy boards.
- `/save`: the one "save the board" command, usable any time — wrap-up's save steps (newest board, status, decisions, retrospect, handoff, continuity-save) plus `/save quick` (checkpoint's zero-question subagent). Saving no longer implies the session ended.
- `/relay` + `skills/relay/continuity-relay`: mandates, relays and the worktree sweep moved out of wrap-up into the closing path (`/close-up-shop` runs `/save` then `/relay`). The script lands the board, then spawns, and takes back the owner of any agent that didn't start.
- `continuity-save --land`: land this save on origin/<default> even when the project hasn't opted in, without changing the setting.
- `lib/continuity-kind-backfill`: proposes `kind` (marked inferred) for every row without one across ~/Projects; dry run by default, `--apply` writes and saves each board; skips boards with uncommitted edits or a running session, and refuses any edit that changes more than kind.
- Coverage map page (`lib/continuity-map.html`): one row per project with its initiatives as named tickets by area, coloured by kind, ringed when running, faded when quiet in the scrubbed week; `continuity-map --publish-dir` stages it with its data for a private artifact.
- `lib/continuity-map`: one JSON snapshot of every board under ~/Projects (rows, folded state, kind, what runs now, weekly board and session activity) for the coverage map page; reads boards only through the audit.
- Optional `kind: feature | maintenance | scaling` on a row, beside the existing `milestone`; the audit reports it and the coverage map colors rows by it.

### Changed
- `/wrap-up` and `/checkpoint` are now aliases for `/save` and `/save quick`. The context-pressure notice sends the agent to `/close-up-shop` (or `/save` then `/relay`'s Context handoff path).

### Fixed
- `continuity-kind-backfill`'s sweep skipped no board that was behind origin's, so it re-wrote stale checkouts (compound, 2026-12-08); it now skips them by the audit's rule. Rows written as `name: value` get no field under them.
- A relay in a project without `push_to_default_branch` saved the new agent's owner and handoff on the feature branch only; the agent, cut from origin/<default>, started cold (agent-tools, 2026-12-08). The relay now lands the board before spawning and spawns nothing if it can't.
- `cb_set_field` put a new field after the blank line and comment that end a row, so it read as part of the next row's comment block; it now lands on the row's last line. Found before the `kind` backfill wrote it onto ~40 boards.

## [0.17.5] - 2026-12-08

### Fixed
- worktree-sweep --remove clears a folder Muxy 2 holds through `agent-spawn done` (terminals, sidebar entry and branch go with it; if done refuses, the folder is kept) and hands a folder that is already gone to `agent-spawn sweep --forget` (its entries go unless an agent is open there); if Muxy doesn't answer, the folder is kept — git removal alone orphaned Muxy's entry (2026-11-23). Needs agent-tools' `muxy-project` exit 4 and `sweep --forget` for gone folders.

## [0.17.4] - 2026-10-19

### Fixed
- **False "CONTINUITY NOT LANDED" on busy repos.** `cc_landed_sources` read `Continuity-Source` trailers from only the last 500 commits of the default branch. It now reads the whole branch, filtered by `--grep`, which takes 0.13s on example-app's 1,581 commits. Why: example-app pushed 657 commits in 14 days, so three landed saves read as pending. Re-landing them, as SessionStart and continuity-save would have done, would have reverted a later board close-out.

## [0.17.3] - 2026-10-19

### Fixed
- **The review's own round counted as activity** — its "continuity: review round" commit stamps area, size and owners on many rows, so the next routine review saw every row as moved and packed them all in full. The audit now skips that commit; on example-app the routine pack falls from 105 KB to 74 KB (19 rows in full to 9).
- **The review skill named `continuity-state` and `continuity-save` without a path** — they live in the startup and wrap-up skills, not `lib/` or PATH; example-app's trial checked the board by hand. The skill now gives both paths.

## [0.17.2] - 2026-10-19

### Fixed
- **"Live now" stayed empty after a go** — the page shows sessions as of its seed, and a round's agents start after that. On "go" the skill now refreshes the review with `continuity-review-seed --live` (only who's running and `live_at`; the round still matches), and the page heads the section "as of <time>". Why: example-app's page said nothing was running while app-1 and lists-5 were.

## [0.17.1] - 2026-10-19

### Changed
- **Page notes clear once they've steered a review** — the seed records the notes the review read (`notes_read`, from `continuity-review-seed --notes`); on "go", once the round is marked sent, a note still reading the same is removed and one edited or written since stays for the next review. Why: a note should steer one review, not every later one.

### Fixed
- **A "go" deleted unread page notes** — step 6 deleted every override document the apply touched, notes included. Apply now prints `overrides_next`, what each document becomes (corrections and keeps go, read notes go, unread ones stay; empty is deleted), and the skill writes exactly that in one batch, pinned to the versions it read before apply (a fresh read would let a note written mid-go be deleted), dropping and retrying any document you changed meanwhile. A correction apply couldn't write (its row left the board) stays; a document holding only its timestamp is deleted; a kept note keeps its timestamp; apply works all this out before touching the board and stops with the board untouched if it can't.

## [0.17.0] - 2026-10-19

### Added
- **Review page: notes per initiative** — a box under each initiative's mini rows; saved on blur into `overrides/<row>` as `notes` (apply ignores it), and a draft survives a re-render. Why: you take notes while reading the review, beside the row they're about.
- **Your notes reach the reviewer** — `continuity-review-pack --notes <overrides.json>` prints a "Your notes from the review page" section; the skill reads the page's overrides before building the pack, and the brief has the reviewer act on each note in that row's line, proposal and suggestion. Why: a note asking "carrier first?" should change what the next review proposes.

### Changed
- **Review page: two-column initiatives table** — the initiative on the left; size, done, activity, waiting on you, who's on it and next session (with Add) as labelled mini rows on the right. Why: eight columns forced a 1060px table and sideways scrolling; two columns fit a laptop and read top to bottom. Mini rows with nothing to say (no activity, nobody waiting, no one on it, no next session) are left out, so a quiet initiative is two lines.
- **Review page: type and spacing pass** — initiative names in the body face at 15px, taller mini rows with faint solid dividers, roomier cells; Claude's mark is a faint offset dotted underline, and the line under each initiative (always Claude's) no longer carries it. Why: every summary line was underlined, which read as noise.
- **Review: short lines, bullets for the rest** — an initiative's `line` is one sentence of at most 160 characters and new `points` (at most three, 160 each) carry the facts and calls; `read` is at most 480; the checker enforces all three, and the brief has the reviewer write to the reader as "you" and leave record forensics out. The page shows the line then bullets, folds bullets past three and a read past three sentences, and splits an older review's long line into a lead and bullets. Why: example-app's lines averaged 319 characters (one 913), unbroken, naming the reader in the third person.
- **Review page: board changes in the row** — an initiative Claude suggests closing, parking or merging (and with no session proposed) shows it as its Next session, with a button named by the change (Close, Park, Merge) and Keep it; Winding down uses the same verbs, and the separate close/park/merge pill beside the status is gone for those rows. Why: "close" beside "polishing" read as a second status, and "Add" didn't say what agreeing does.
- **Review page: "Next step" row laid out** — renamed from Next session (it now holds board changes too); the kind pill sits above what the step does, the buttons top-right, and mini-row labels line up with the first line of their value. Why: the pill, text and buttons wrapped differently on every row.

## [0.16.0] - 2026-10-19

### Added
- **Areas on the board (optional)** — a top-level `areas:` list (name, what, open question) and, on a feature, `area`, `size` (S/M/L/XL), `aspiration` and `inferred` (the fields Claude guessed). The audit lists areas with their initiative counts and flags an unknown area or size, keeping the value; startup's large-board summary keeps them. Boards without areas behave as before.
- **Review facts in the audit** — the review window (since `settings.last_review`, else 14 days), per row the board edits and dates in it and the cited PRs that merged in it, and the sessions running now from `wt:status` matched to a row by its `owner` (or flagged as a name match). No model call; without `wt:status` sessions read "unavailable". Why: the review page shows where activity went and what is live, and these were the facts a reader spent tokens reconstructing; 13 s on example-app's 94 KB board.
- **The reviewer brief** (`skills/continuity-review/reviewer.md`) and `lib/continuity-review-check` — what a reviewing Claude reads and writes in routine and full mode, and a checker that rejects malformed output and chores that need a yes or touch anything live. `settings.product_doc` names the product document once; the audit reports whether it exists. Why: three hand-written briefs drifted in format and cost; the brief and its checker make a review repeatable.
- **`lib/continuity-review-pack`** — builds, with no model call, the one file a reviewer reads: the audit, each initiative that moved in the window in full (finished steps left out in routine mode) with the open parts of its decisions file and its handoff, quiet ones as a line, gotchas, code commits (newest 80) and merged PRs in the window; `--full` adds the product document and every initiative in full. Why: a routine reader that gathered its own inputs used 160k tokens in 23+ tool calls; example-app's routine pack is 104 KB.

- **The review page** (`skills/continuity-review/page.html`) and **`lib/continuity-review-seed`** — one table grouped by area (Live on top, wind-down, chores, a checkout bar counting sessions against limits of 1 live, 3 reporting back, 3 quiet). Claude's judgments carry a mark; correcting a size, area or aspiration, or keeping an initiative Claude would wind down, writes an override the next review applies to the board. Each project publishes its own copy and seeds it. Why: seven prototypes on example-app settled the shape; data no longer lives in the page.

- **`/continuity-review`** — the board review, end to end: audit, pack, a routine reviewer as one tool-free call (`lib/continuity-review-oneshot`, ~61k tokens on example-app against an agent's 128k) or a full one as an agent, seed, then publish the project's page (URL in `settings.review_url`) or refresh it. On "go" it applies the confirmed round with `lib/continuity-review-apply` (your corrections, areas and sizes marked `inferred`, `settings.last_review`, starters as new initiatives), asks once before each close or merge, keeps within the capacity lanes, and starts one agent per session (a message instead when an agent is already on it). Board writers (`cb_set_setting`, `cb_set_field`, `cb_set_areas`, `cb_add_row`) join the reader in `lib/continuity-board.sh`. Why: the review is how one person decides where many agents go next.

### Changed
- **`/startup` and wrap-up offer the board review in one line** — startup, when nothing is waiting to resume and the last review is over 7 days old (or there has been none and the board has 8+ features); wrap-up, when the session changed 3 or more features or added one. Why: the review should come up at the moments of choosing direction without getting between the user and a quick start.
- **Wrap-up marks a re-learned gotcha** — when a session hits something an existing gotcha already warned about, wrap-up appends `(re-learned <date>)` to that gotcha instead of writing another; the audit reports each gotcha's `relearned` dates and the reviewer names gotchas that keep being re-learned or never are. Why: a gotcha that works leaves no trace, so re-learning is the only signal of whether one is reaching sessions.
- **`/continuity-prune` trims decisions files only** — stale features, finished steps, gotchas and dead `blocked_by` edges moved to `/continuity-review`, which proposes them with facts from the audit and a yes per change. Trimming an over-budget decisions file stays here until the review can do it.

### Fixed
- **The audit reads the same board as `continuity-state`** — origin's when other sessions landed continuity this checkout lacks, with `board.source` saying which. Why: on a stale checkout the audit's step counts disagreed with the board the reviewer read. Why: the board review re-inferred example-app's areas and sizes on every pass, most of a ~150k-token read; stored, a routine review only reads what changed.

### Added
- **Context-handoff notice** — a `PostToolUse` hook (`hooks/context-pressure.sh`) tells the main agent that it has used 60% of its context window and should finish its task and run wrap-up. It speaks once, and again only after usage has fallen below half the threshold (a compaction). The share is of the session's own window, so it holds for any model; `CONTINUITY_HANDOFF_PCT` moves it. A hook is not given context figures, so a status line command must write `{"used", "size"}` to `~/.claude/state/continuity-context/<session_id>.json`; with no file the hook is silent. Subagents and projects without `.continuity/` get no notice. Why: agents cannot see their usage, and five sessions judged "approaching the limit" by feel, stopping between 26% and 56% of a 1M window.

### Changed
- **Wrap-up relays without asking on a context handoff** — when the session is ending for context, a feature with one not-done ungated step gets a mandate (normally two), and mandated features are relayed to new agents with no question: four at most, never the same unfinished step twice, and with the session's branch pushed and handed over. Why: the session can't continue the work, so "leave it for the next session" stopped it until the user noticed; the stopped sessions ended with "start a fresh session".
- **SessionEnd clears the session's context-meter files.**

### Removed
- **`/checkpoint`'s context estimate and `/clear` nudge** — it guessed usage from the conversation against 60k and 120k bands sized for a 200K window, then told the user to `/clear` and run `/startup`. The context-pressure hook measures instead.

## [0.15.0] - 2026-10-11

### Added
- **Milestone rows (optional)** — a row with `kind: milestone` owns `claims`, each with `text`, `status` (true, false or unknown), `evidence` and an optional `waits_on`. The audit lists them and flags a claim marked true with no evidence; a large board's startup summary shows them as a count; a milestone with no steps is not reported as finished. Boards without milestones behave as before. Why: example-app's invite rehearsal was already 22 rows of this shape inside a handoff file, where nothing could check it.
- **`lib/continuity-audit`** — prints JSON facts about a board: per row its open and done steps, open gated steps and cited PRs, with flags for building/polishing rows that have nothing open and feature rows filed under `workflows:`; plus decisions files over 30 lines, each gotcha's age from git history and the list against its 10-line cap, PR states from one `gh pr list` ("unknown" without gh), secret-looking strings by path and line (never the value) and tracked files under `.continuity/` that aren't plain text. Why: the board review page and skill read this and nothing else, so board storage can change without touching them; example-app's first review needed three hand-run audits.

### Changed
- **`/startup` summarises a board over 16 KB** — `continuity-state` prints each row's short fields, its steps as `N open, M done` and each gotcha's first line; `continuity-state row <name>` and `continuity-state gotchas` read the rest, and startup fetches only the row it will use. Smaller boards print exactly as before. `lib/continuity-board.sh` is the one reader of the board's layout. Why: example-app's board cost 92 KB (about 23,000 tokens) at every startup; the summary is 9 KB.

## [0.14.0] - 2026-10-01

### Fixed
- **A relay whose agent didn't start no longer leaves the feature owned by it** — wrap-up judges each spawn by agent-spawn's exit status (0 only for a verified running agent); on failure it removes `owner`, restores the handoff's branch name, keeps the mandate and saves once. Why: wrap-up reported "RELAY: … spawned" for agents that never ran, and every later /startup refused to resume the feature.
- **Each relayed agent gets its own directions** — the summary copies each spawn's `Open it:` line under its RELAY line. Why: under Muxy 2 the directions were dropped, and with several relays they weren't tied to their agents.

### Removed
- **The `Switch to it:` relay line** — agent-spawn's `Open it:` line replaces it on every backend (the switch command is behind `agent-spawn --detail`).

## [0.13.0] - 2026-09-29

### Changed
- **One set of rules for continuity commits** — `lib/continuity-commits.sh` decides landed / sync / merge / mixed / pending, finds the default branch and counts how far behind a checkout is, for `continuity-save`, `continuity-state`, `away` and both hooks, classifying each range with one `git log` scan instead of several git calls per commit. The hooks now also find the default branch without `origin/HEAD` (falling back to `origin/main` or `origin/master`), as `continuity-save` already did. Why: four scripts had drifted — the hooks treated merges as mixed only by accident, and `continuity-state` missed sync commits.

## [0.12.0] - 2026-09-29

### Changed
- **One handoff per feature** — handoffs live at `.continuity/handoffs/{feature}.md` (a legacy `handoff.md` is still read). Wrap-up can relay several mandated features at once (one question, one save, one agent each), and a relayed agent's `/startup` resumes the feature whose `owner` is its checkout. Why: parallel relays in example-app had to improvise per-feature files because a second relay's `handoff.md` would overwrite the first's. Scenario: two features relayed in one save with separate handoffs; the `widgets-1` checkout resumed widgets from its own file and ignored `reports`.

### Fixed
- **Startup's owner rule needs work left** — a checkout resumes an owned feature only when it has `in_progress` or a handoff, and with several owned features picks the newest mandate. Why: a finished take-over left `owner` set, which would force-resume forever.
- **Legacy `handoff.md` is matched by feature** — it counts for a feature (and wrap-up deletes it) only when its `<task>` names that feature. Why: with per-feature handoffs, an unlabeled legacy file could brief the wrong feature.
- **Relaying more than four features** — the relay question offers the four most-worked features and names the rest in the summary. Why: the question holds four options, and extras were silently never offered.
- **`continuity-state` hardening** — works without git; this checkout's own landed saves and peer commits a sync already took in don't count as "behind"; the fetch can't prompt or hang and keeps your `core.sshCommand`; `show` refuses paths outside `.continuity/`. Why: code review of the new script.
- **Re-sync edge cases** — merge commits no longer disable the branch sync, and no sync happens while `/away`'s brief is on the branch (it would widen `/back`'s replay). Why: code review reproduced both.
- **Feature-branch PRs no longer conflict on `.continuity/`** — after landing on the default branch, `continuity-save` adds a `continuity: sync` commit (trailer `Continuity-Sync:`) so the branch's `.continuity/` matches `origin/<default>`; sync commits are never re-landed or flagged by the hooks, and no sync happens while a mixed code+continuity commit is held back. Why: example-app's PR #33 went CONFLICTING on `feature-status.yml` once master's board moved past the branch's own continuity commits.
- **Relayed agents no longer stall on their first command** — startup gathers state with one bundled script, `continuity-state` (identity, board from origin when stale, handoffs, last activity, log, uncommitted; `show <path>` reads any `.continuity/` file from the same source), instead of shell the agent composes. Why: in example-app all three relayed agents sat on a "cannot be statically analyzed" permission prompt from startup's compound state-gathering command.

## [0.11.0] - 2026-09-29

### Added
- **`/away` and `/back`** — hand a mid-stream task to a Claude Code cloud session and take it back. `/away` writes `.continuity/away.md` from the conversation, commits and pushes the branch (never the default branch), starts `claude --cloud` under a pseudo-terminal, and marks the feature `away:`; `/back` parks the session, finds its `claude/*` branch by ancestry, fast-forwards, and briefs. Why: leaving the laptop mid-task used to stop the work; a spike showed cloud sessions can only push `claude/*` branches and can't be started with `-p`, which shaped the script.

### Changed
- **`continuity-save` and hooks ignore `.continuity/away.md`** — it rides on the feature branch only, and a commit touching it is never landed on the default branch. Why: the cloud rewrites the brief as it works; landing it would create merge conflicts on the default branch for a file that's deleted on return.
- **Startup shows features that are away** — a feature with `away:` opens the output as `☁ … in the cloud` and isn't resumed locally. Why: a new local session would otherwise start the same work the cloud is doing.

## [0.10.0] - 2026-09-29

### Changed
- **`/checkpoint` saves with `continuity-save`** — it now ends by committing `.continuity/` and, with `push_to_default_branch`, landing it on `origin/<default>`, then reports the script's first line. Still zero questions, and a conflict is reported rather than resolved. Why: a feature-branch session checkpointed for a day while the default branch's board stayed stale, so a relay spawned from it would have redone shipped work.
- **Relay starts the new agent on `/startup`** (wrap-up Step 6b) — it calls `agent-spawn {name} --prompt "/startup"` (name first, so an older agent-spawn ignores the flag) and drops the follow-up cross-session message. Why: spawned sessions sat idle at a bare prompt, and the nudge message could be held for approval.
- **Relay summary gives the switch command** — when agent-spawn prints `Find it: <command>`, wrap-up's summary copies it as `Switch to it: …` (now `muxy switch-project <main> && muxy switch-worktree <path>`, by path because Muxy labels worktrees by branch). Why: that hint only reached the calling agent, so a user on another project had no way to the new tab. (agent-spawn now opens the tab in the user's current view of the project rather than the new worktree's own view.)

## [0.9.0] - 2026-09-29

### Added
- **Mandates** — when a feature's next steps form a clear chain (2+ not-done, ungated head, each step concrete enough to act on cold, no other owner), wrap-up writes the relay-shaped handoff and `mandate: <date>` automatically, with no owner, and reports `MANDATE: … (say "drop the {feature} mandate" to remove)`. Why: sessions often end with an obvious bundle of work that the next session should pick up as a commission, whether or not an agent is spawned now.
- **Startup offers a waiting mandate first** (Step 1c) — an unclaimed mandate leads the output whatever its age, with first action, stops and environment, a "check recent commits" note past 3 days, and **Take it / Not now / Drop it**. Taking it claims `owner` and saves before any work starts, so other checkouts see it as owned; the brief says so when the claim only reached this checkout.

### Changed
- **Relay folds into the mandate** — wrap-up's relay question is now "continue with a new agent now, or leave it for the next session?", asked only when `agent-spawn` exists; the mandate is written either way. Scenario runs: baseline wrap-up wrote no mandate without a spawner and baseline startup treated a 5-day-old mandate as the user's own in-progress work; with the change, wrap-up wrote mandates only for concrete, ungated chains (none for vague or gated steps), and startup led with the commission, claimed it on origin on "Take it", and removed it on "Drop it".

## [0.8.0] - 2026-09-29

### Added
- **Clear finished worktrees (wrap-up Step 6c)** + bundled **`worktree-sweep`** — lists worktrees under `.claude/worktrees/` that are clean, fully on a remote, not in use by a live session, and not held by another session's lock (this session's own subagent locks and dead-pid locks count as finished); wrap-up asks once and removes them without `--force`. Why: each agent worktree carries a full checkout and `node_modules` (~356 MB each in example-app, 4.3 GB total) and nothing removed them after their work landed; baseline wrap-up only noted them as a blind spot.

## [0.7.0] - 2026-09-28

### Added
- **Chain ownership (`owner:` on a feature)** — startup compares a feature's `owner` with this checkout's worktree name; another agent's chain is shown as `(owned by …)` and never fast-resumed. Why: in scenario tests, 3/3 baseline startups told a non-owner session "Resuming widgets", which invites duplicate work on a relayed chain.
- **Gated steps (`gate:` on a next_step)** — `approval` or `"decision: <question>"`; startup renders `⛔` and says "stop and ask" when the next step is gated. Why: stops lived only in handoff prose, invisible to anything that reads the board.
- **Relay (wrap-up Step 6b)** — after saving, when the worked-on feature has 2+ not-done steps, an ungated head, and `agent-spawn` exists, wrap-up asks once whether to hand the chain to a new agent. On yes it sets `owner`, writes a relay handoff (`<stops>`, and an `<environment>` filtered from gotchas/blind_spots to the chain's files), saves again, and spawns. Why: sessions often end with obvious next work; waiting for someone to run `/startup` is pure latency. Baseline wrap-up offered it 0/2 times; with the step, 4/4 offered or relayed, and a gated head skipped it.
- **Skill scenario fixtures** in `tests/skill-scenarios/` — build a bare origin + clones for running skills against in subagents (stale handoff + ownership; relay-ready).

## [0.6.0] - 2026-09-26

### Added
- **`continuity-save`** (wrap-up skill script) — the new "Make It Durable" step. Commits only `.continuity/` (never code or `last-activity.txt`), and with the opt-in `settings: { push_to_default_branch: true }` lands it on `origin/<default>` by re-applying just the `.continuity/` diff via three-way `git merge-tree` — so a worktree branch's unmerged code is never shipped. Fast-forward only, never forces; each landed commit carries a `Continuity-Source:` trailer. `--resolve` lands a hand-merged `.continuity/` after a conflict. Why: continuity lived in git but nothing committed or pushed it, so edits died with deleted worktrees and other checkouts' boards went stale.
- **Wrap-up Step 0: edit the newest board** — fetch, and if `.continuity/` is behind origin and untouched locally, `git restore` origin's copy before editing, shrinking the conflict window from a session to a minute.
- **`WorktreeRemove` hook** — refuses to delete a worktree with uncommitted `.continuity/` changes, or (when opted in) continuity commits not on `origin/<default>`.
- **Unlanded-continuity notice** in the `SessionStart` hook — flags continuity-only commits from the last 14 days sitting on local branches but not on `origin/<default>` (local refs only, no fetch).
- **Startup freshness check** — fetches and, if this checkout is behind on `.continuity/`, reads the board from `origin/<default>` and says so.

### Fixed
- **`session-start.sh` emitted top-level `additionalContext`**, which Claude Code doesn't read for SessionStart — the `/continuity-init` hint likely never reached the model. Now `hookSpecificOutput.additionalContext`.

### Changed
- **Minimal wrap-up never skips the save step**, and `/checkpoint` documents that it stays local until wrap-up.

## [0.5.0] - 2026-08-20

### Added
- **`## Ruled out`** in decision files — tested-and-abandoned approaches, one line each (`approach — why it failed`). Recorded by wrap-up, checkpoint, and continuity-recover when a real dead end occurred; startup replays them in every brief (fast-resume, resumed, next, cold) so the next session doesn't re-walk a known dead end. Pruned when the code path that would hit them is gone. Fills the one gap rationale-for-a-decision doesn't cover: the negative space of what was tried and rejected.
- **`/continuity-prune`** command — proposes stale or over-budget decisions, parked features, dead `blocked_by` edges, and untrue gotchas for removal, each with a reason. Human confirms (apply all / pick / cancel); never auto-deletes. Reports that git history is the archive.
- **Top-level `gotchas`** list in feature-status.yml — durable, project-wide facts (env quirks, non-obvious wiring) that stay true across sessions. Hard-capped ~10 lines, pruned when no longer true, surfaced only on cold-return startup to protect the budget. Distinct from session-scoped `blind_spots`.
- **Optional within-file ADR handles** — a short `D1`/`D2` prefix on Decided items so Open/Ruled-out items can reference them ("see D2"). Local to the file; retire when the decision is pruned — not an append-only ADR log.

### Changed
- **Retrospect grades on the necessary-and-sufficient test** — "would the next session have enough to resume, with nothing it could delete and still succeed?" — and routes each note to the right home: tested dead ends to `## Ruled out`, durable facts to `gotchas`, everything else to `blind_spots`. Keeps `blind_spots` from becoming a catch-all.
- **Prune guidance** in wrap-up/checkpoint now states git history is the archive — pruned items are recoverable via `git log`, so there's no need to hoard stale entries "just in case."

## [0.4.0] - 2026-08-19

### Added
- **Retrospect step** in wrap-up and checkpoint — outgoing Claude asks "what might the next Claude miss?" and grades completeness 1-10. Saves to `last_session.blind_spots` in feature-status.yml. Startup surfaces these as "Watch out for:" in the brief.
- **Optional `blocked_by`** — per-feature intra-phase dependency edges in feature-status.yml. Startup marks a feature unworkable while any sibling it lists is still active (not polishing/parked/superseded), shown as "(blocked by {name})". Refines `phase` within same-phase clusters; fully additive — features without `blocked_by` evaluate exactly as before.
- **Decision/task markers** — optional `[decision]`/`[task]` prefixes on Open items in decision files; startup leads with `[decision]` items since they gate building.
- **Fog-of-war section** — optional `## Not yet specified` in decision files for decisions you can see coming but can't phrase yet (distinct from backward-looking `blind_spots`). Low-friction path for side-chat insights; surfaced in cold-return orientation.

### Skill routing
- Added a global `skill-routing` rule (in the user's `~/.claude/CLAUDE.md`, not this repo) that de-conflicts Continuity, Superpowers, and mattpocock-skills: TDD/debugging route to Superpowers, code-review/grilling/prototype/etc. route to Pocock, session boundaries route to Continuity.

## [0.3.0] - 2026-03-16

### Added
- **Phase sequencing** — optional `phase:` field on features for cross-feature ordering. Startup computes a phase frontier so Claudes know what's workable vs blocked.
- **Adaptive startup modes** — startup detects resumed/next/cold sessions and adjusts. Mid-stream resumption shows "step 3 of 7" progress instead of full dashboard.

## [0.2.1] - 2026-03-16

### Added
- **Workflows** — `workflows:` section in feature-status.yml for repeatable operations (incident response, metrics refresh, etc.) with trigger, steps, last_run, artifacts.
- **`next_steps` field** — ordered list replacing lossy one-liner `next:`. Supports plain strings and `{step, done}` objects for cross-session progress tracking.
- **Minimal wrap-up mode** — context-pressure path that updates only next_steps, in_progress, and last_session.

### Fixed
- continuity-recover init flow for projects with `.continuity/` but no features defined.

## [0.2.0] - 2026-02-20

### Added
- **`continuity-recover` command** — reconstructs continuity state from session JSONL transcripts when wrap-up didn't run (crash, context exhaustion).
- SessionStart hook and startup edge cases.

## [0.1.0] - 2026-02-18

### Added
- Initial plugin: feature-status.yml, decisions files, startup/wrap-up skills.
- `continuity-init` command to scaffold `.continuity/` in new projects.
- SessionEnd hook writing `last-activity.txt`.
- pre-compact hook backing up transcript JSONL.
