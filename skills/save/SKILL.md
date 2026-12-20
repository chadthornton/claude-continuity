---
name: save
description: Save the board — feature status, decisions, blind spots, handoff — and commit it, any time; the session carries on afterwards. Use when the user says "/save", "save", "save state", "save progress", "checkpoint", "wrap up", "update status", "write handoff", "park this" or "I'll pick this up another day", or when /wrap-up or /checkpoint runs. "/save quick" (or /checkpoint) is the zero-question version. Ending a session — relaying its work to new agents, clearing finished worktrees, closing it — is /relay and /close-up-shop, not this.
---

# Save

Update the project's continuity state so the next session can pick up smoothly, and make it durable. This should feel like updating a few lines in two files, not writing a report. Saving never means the session is over: nothing here relays work, clears worktrees or closes anything. That is `/relay` (and `/close-up-shop`, which runs `/save` then `/relay` and closes).

## Modes

- **Full** (`/save`, `/wrap-up`): Steps 0–7 below.
- **Quick** (`/save quick`, `/checkpoint`, "checkpoint", "save progress" mid-task): see **Quick save** at the end. Zero questions, run as a subagent.

## Prerequisites

The project must have a `.continuity/` directory with `feature-status.yml`. If it doesn't exist, suggest running `/continuity-init`.

## Flow

### Step 0: Edit the Newest Board

In a git repo with an `origin` remote, other sessions (other worktrees, other machines) may have landed continuity updates since this checkout was cut. Editing a stale copy is how conflicts are born. Before touching any file:

1. `git fetch -q origin <default>` (default = `git symbolic-ref --short refs/remotes/origin/HEAD`, minus `origin/`).
2. If `git log --oneline HEAD..origin/<default> -- .continuity` is non-empty **and** `.continuity/` has no local changes (`git status --porcelain -- .continuity` empty, ignoring `last-activity.txt`) **and** this branch has no continuity commits missing from origin, run `git restore --source=origin/<default> --staged --worktree -- .continuity ':(exclude).continuity/last-activity.txt'`. `restore` (unlike `checkout`) also removes files origin deleted, such as a stale `handoff.md`.
3. Otherwise edit in place — Step 6 merges three-way and reports a conflict rather than overwriting.

Skip this step if there is no remote or `.continuity/` is gitignored.

### Step 1: Identify What Changed

Review the current session's work:

- What feature area or workflow was the focus?
- Were any decisions made? (New approaches chosen, alternatives rejected, constraints discovered)
- Were any open questions resolved? Any new ones discovered?
- Is the work at a clean stopping point, or mid-stream?

If it's not obvious from conversation context, ask the user briefly.

### Step 2: Update feature-status.yml

Read the current `.continuity/feature-status.yml` and update the relevant section.

**If the session worked on a feature**, update:

- **status** for the worked-on feature (exploring → building, etc., if it changed)
- **next** — short label for the next move (shown in dashboard table)
- **blocked_by** (optional) — if this feature can't start until a sibling feature lands, set `blocked_by: [sibling-name]`. Only add it where a real dependency exists; most features need none. Remove the entry once the blocker is `polishing`/`parked`/`superseded`.
- **next_steps** — ordered list of specific, actionable steps for the next session. These should be concrete enough that a fresh Claude can act on them without re-reading the conversation. Include file paths where relevant. Aim for 3-7 items. This is the primary handoff mechanism — don't compress a multi-step plan into the `next` one-liner.
  - **Step completion tracking:** When steps use the `{step, done}` object format, mark completed steps as `done: true` rather than removing them. Add new steps discovered during the session at the end with `done: false`. This preserves the progress trail so the next startup can show "step 3 of 7" instead of a context-free list.
  - If all steps are done and the work is at a clean stop, replace with a fresh list for the next phase of work.
  - If steps are plain strings, it's fine to rewrite the list as usual — or upgrade to `{step, done}` format if the work is clearly multi-session.
  - **Gates (optional):** add `gate: approval` to a step that needs the user's explicit go-ahead (prod deploy, data migration, spend), or `gate: "decision: <question>"` to a step blocked on an unmade choice. Startup and relay stop at gated steps.
  - **Write the question to be answered cold.** `/startup` may show it days later, in a new session, with nothing else on screen. State the choice, what it costs, and your recommendation: `gate: "decision: build a 10-city pilot for about $0.05 in model spend? Recommended: yes"`, not `"decision: pilot go/no-go"`. For `gate: approval`, the step's own text does that job. If several questions are open at once, give each its own gated step, next to each other and before the work that depends on them; they are shown together.
  - **Leave `asked` alone.** When the next open step is gated, continuity-save stamps the feature in `last_session.feature`, and any other whose question you changed, with `asked: {session, checkout, saved}`. It removes the stamp once that step is open work. So set `last_session.feature` to the feature that waits on the user.
- **summary** — one-line current state
- **in_progress** — set to a task description if mid-stream, `null` if at a clean stop
- **owner** — set by a relay (`/relay`) or by a session that takes a mandate (startup). If this checkout is the owner and its chain is finished, or the user said "take over {feature}", set `owner` to this checkout's name (`basename "$(git rev-parse --show-toplevel)"`) or remove it when the work is at a clean stop.

**If the session ran a workflow**, update:

- **last_run** — today's date
- **steps** — if the workflow steps evolved or need updating based on what was learned, update them. Workflows improve over time.
- **summary** — if the workflow's description needs clarifying, update it
- Don't set `in_progress` for workflows — they're either done or they aren't. If interrupted mid-workflow, set it on the top-level `in_progress` field.

**Minimal wrap-up (context pressure):** If the user mentions token pressure, or the session is being cut short, do a minimal wrap-up: update only `next_steps` (mark done/not-done), `in_progress`, and `last_session`. Skip decisions file updates — preserving where-you-are matters more than capturing rationale when tokens are scarce. **Never skip Step 6 (Make It Durable)** — it is one command, and a minimal update that isn't saved is no update. A session ending for context can't continue the work itself: after this save, it goes on to `/relay`'s **Context handoff** path (or `/close-up-shop`, which runs it).

**Always update:**

- **last_session.date** — today's date
- **last_session.summary** — one sentence about what happened
- **last_session.feature** — which area or workflow was worked on

Keep the YAML concise. Don't add commentary.

### Step 3: Update decisions/{feature}.md

Read the current decisions file for the worked-on feature. If it doesn't exist, create it.

**Add new decisions** to the "Decided" section:
- Include the *why*, not just the *what*. One sentence of rationale.
- Example: "NSOutlineView for file browser, not SwiftUI OutlineGroup. OutlineGroup has known bugs with dynamic content updates."
- *Optional stable handle:* if an Open item or Ruled out entry needs to point back at a decision, prefix it with a short within-file handle (`D1`, `D2`, …) and reference it as "(see D2)". Handles are local to this file and retire when the decision is pruned — don't build a permanent numbered log.

**Record ruled-out approaches (optional).** If the session tried an approach and abandoned it, add one line to a `## Ruled out` section: `approach — why it failed`. This is the negative of a decision — it stops the next session from re-walking a dead end. Only record real, tested dead ends; don't speculate. Prune an entry once the code path that would have hit it no longer exists.

**Add new open questions** to the "Open" section:
- Describe the question and any known constraints.
- Example: "File browser refresh strategy: poll with timer vs FSEvents. FSEvents is more efficient but adds complexity."

**For a question the user owes an answer to** (a gated step), the open item also holds the argument so far: your recommendation, what the user objected to or proposed, and what that changed. Write where the discussion ended up, not its history. If it overturned a line under "Decided", fix that line too. A fresh session has only this to go on.

**Resolve open questions** that were answered during the session:
- Move them to "Decided" with the resolution, or simply remove if no longer relevant.

**Optionally mark open items by kind.** If it clarifies triage, prefix an open item with `[decision]` (answer is a choice, resolve before building) or `[task]` (queued work, nothing to decide). Unmarked items are fine — don't force markers.

**Capture fog (optional).** If a decision is clearly coming but you can't phrase it sharply yet, add one line to a `## Not yet specified` section in the decisions file. Don't invent fog — only record a real, not-yet-specifiable decision. This is the low-friction path for side-chat insights: a brainstorm that shifts direction leaves its trace here instead of evaporating.

**Prune stale items:**
- Decided items that are old and fully absorbed into the codebase can be removed. They live in MEMORY.md or the code itself at that point.
- Aim to keep the file under ~30 lines.
- Prune without fear: git history is the archive. Anything you remove is recoverable via `git log`/`git blame` on the decisions file, so there's no need for an "archive" section or keeping stale items "just in case."

### Step 4: Retrospect

Before finishing, pause and ask yourself: **"What might the next Claude miss?"**

Think about things you learned during this session that aren't obvious from the code, git history, or the decisions file — implicit assumptions, gotchas, or context that would cost the next instance time to rediscover.

Write 2-5 bullet points, then grade the handoff on the **necessary-and-sufficient test**: *would the next session have enough to resume, with nothing it could delete and still succeed?* Score 1-10. Below 7 means something important is missing (look again at decisions and next_steps) or there's noise to prune.

Examples of good retrospect items:
- "The SwiftUI preview crashes if you don't set the environment object — not obvious from the error message"
- "The user wants the sidebar to feel like Finder, not like a typical IDE file tree"
- "There's a circular dependency between Canvas and Renderer that isn't in the decisions file yet"

**Route each item to the right home** — blind_spots is not a catch-all:
- **Tested dead end** ("we tried FSEvents, it fails in sandboxed apps") → a `## Ruled out` line in the decisions file, not a blind spot. It's about that feature and should be pruned with it.
- **Durable project-wide fact** ("the test harness needs `CI=1` set") → the top-level `gotchas` list (see below). It stays true across many sessions, so it shouldn't evaporate on the next save.
- **Everything else** (this-session assumptions, preferences, easy-to-miss context) → `last_session.blind_spots`, a list in `feature-status.yml`. These are session-scoped and naturally replaced on the next save.

**Check the existing gotchas first.** For anything this session learned the hard way (a retry, a dead end, a rediscovery), look for a gotcha that already warned about it. If one did, the warning didn't reach this session: don't add another; append ` (re-learned {today})` to the end of that gotcha's text, inside its quotes. The board review counts these markers: a gotcha re-learned often needs a better home (in the code, or a check), and one never re-learned in months may be safe to drop.

**Promote to `gotchas` sparingly.** Only a fact that will still bite three sessions from now belongs there. Keep the list under ~10 lines and prune any entry that's no longer true — it loads on cold return and competes for the startup budget. When in doubt, it's a blind spot, not a gotcha.

### Step 5: Write Handoff Block (if mid-stream)

Only if `in_progress` is set — the user is stopping mid-task and needs the next Claude to pick up exactly where they left off. A save between steps of a session that carries on is a clean stop: no handoff.

Write a `<handoff>` block following this format:

```xml
<handoff>
<!--
  Claude: Read ONLY this block first.
  Start with <first-action>, expand context only if stuck.
-->

<task>Single atomic deliverable</task>
<status>in-progress</status>

<first-action>
What to do next — specific file path and 3-5 bullets.
</first-action>

<verify>
How to confirm it works.
</verify>
</handoff>
```

Write this to `.continuity/handoffs/{feature}.md`, one file per feature, so parallel agents never overwrite each other's handoff. Keep it minimal — just enough for the next Claude to continue without re-reading the whole conversation.

If the session ended at a clean stopping point, delete that feature's handoff if it exists — it's stale. Delete a legacy `.continuity/handoff.md` only if its `<task>` names this feature.

### Step 6: Make It Durable

Edited files are not saved state. `.continuity/` lives in git, so an uncommitted edit dies with its worktree, and a commit on a feature branch is invisible to every other checkout's `/startup` until that branch merges. Run the save script, which lives beside wrap-up (other skills, hooks and allow rules call it by that path):

```
<this skill's base directory>/../wrap-up/continuity-save -m "continuity: <one-line summary>"
```

Invoke it by its absolute path (it is executable) — not via `bash <script>`, which some worktree guards refuse. It:

- commits **only** `.continuity/` (never `last-activity.txt`, never code, and leaves anything else the user staged untouched);
- if the project opted in with `settings: { push_to_default_branch: true }` in `feature-status.yml`, lands those commits on `origin/<default>` — re-applying just the `.continuity/` diff with a three-way `git merge-tree`, so code on the current branch is never shipped. It fast-forwards only, never forces, and stamps each landed commit with a `Continuity-Source:` trailer;
- after landing from a feature branch, adds one `continuity: sync` commit so the branch's `.continuity/` matches `origin/<default>`. The branch's PR then can't conflict on continuity files unless the board moves again before it merges, and the next save re-syncs it. The sync commit carries a `Continuity-Sync:` trailer and is never landed again;
- without the setting, commits on the current branch and says whether that is on the default branch.

Invoking save is consent to commit (and, when opted in, push) `.continuity/` — nothing else.

**Report its first line verbatim in the Step 7 summary.** Don't soften a failure:

- `SAVED …` — done.
- `SAVED ON BRANCH ONLY` / `SAVED LOCALLY` — tell the user continuity is not on the default branch yet and why.
- `CONFLICT` (exit 2) — another session changed the same lines. Nothing was pushed; the commit is safe on this branch. Resolve: `git restore --source=origin/<default> -- .continuity`, re-apply this session's edits, then run `continuity-save --resolve`, which lands this checkout's `.continuity/` as-is and marks the earlier commits landed.

A `WorktreeRemove` hook refuses to delete a worktree with uncommitted or unlanded `.continuity/` changes, and `SessionStart` flags unlanded continuity commits on any local branch — so a skipped Step 6 surfaces instead of vanishing.

### Step 7: Confirm

Print a brief summary of what was updated:

```
Updated .continuity/:
  feature-status.yml — Canvas Types: exploring → building
  decisions/canvas-types.md — +1 decided, +2 open, -1 resolved
  handoffs/canvas-types.md — removed (clean stop)
  SAVED: 5ee1f0c landed on origin/master (from feature-x)

Waiting on you: {each question of a gated next step, in full — omit when there is none}

Blind spots (7/10):
  • The WebKit content sizing workaround only applies to the split view — full-screen mode uses a different layout path
  • User prefers Finder-style navigation feel, not IDE-style
```

**Review offer.** If this session changed 3 or more features in `feature-status.yml` (status, steps marked done or added, a feature added) or added a feature, end the summary with one line:

```
Several features changed. Say "review the board" to see where effort goes next.
```

Otherwise print nothing about reviews.

**Phase gate note:** If the worked-on feature has a `phase` field and higher-phase features exist in the YAML, append a phase status line:

- If the feature's status is now `building` or `exploring` → `"Phase N is underway. Phase N+1 unblocks when it completes."`
- If the feature's status is now `polishing` or `parked` → `"Phase N complete. Phase N+1 is now unblocked."`

This is informational — it helps the user (and the next startup) understand where the project stands in its phase sequence.

## Quick save

The mid-task version: capture what's been decided and where things stand, ask nothing, change no status, and carry on.

**Run it as a subagent** to protect the main session's context (the same pattern `/startup` uses). Before dispatching, resolve continuity-save's absolute path (`<this skill's base directory>/../wrap-up/continuity-save`; if the base directory is unknown, `ls -d ~/.claude/plugins/cache/*/claude-continuity/*/skills/wrap-up/continuity-save | sort -V | tail -1`) and pass it to the subagent with the relevant conversation. The subagent:

1. **Picks the feature without asking:** the top-level `in_progress` feature, else `last_session.feature` if it is today's, else what the conversation worked on. If it genuinely can't tell, it takes the most recently active one and says so in the confirmation.
2. **Updates `decisions/{feature}.md`** as Step 3 does: new decisions with their why, new open questions, `## Ruled out` lines for tested dead ends, resolved questions moved or removed, pruned past ~30 lines.
3. **Updates only these board fields:** `last_session` (date, summary of the session so far, feature, `blind_spots` from a Step 4 retrospect), `next_steps` (mark `done: true`, append new ones, keep a gated step's question current, as Step 2 says) and `next`. It leaves `status`, `in_progress` and `summary` alone and writes no handoff: the session is continuing.
4. **Saves:** `<continuity-save path> -m "continuity: checkpoint {feature}"`. Whatever its first line says (`SAVED …`, `SAVED LOCALLY`, `CONFLICT`, `SKIP`), report it as-is and move on: a conflict waits for the next full save, and the commit is safe on this branch meanwhile.
5. **Returns:**

```
Saved {feature} (quick): {N} decisions, {N} questions added.
Next: {next}
Blind spots ({grade}/10): {1-2 most notable, inline}
Saved: {continuity-save's first line}
```

Don't estimate context usage or advise `/clear`: an agent can't see its own usage. The context-pressure hook says when to hand off.

## Guidelines

- **Speed over completeness.** A full save should take < 1 minute; a quick one under 30 seconds, with zero questions. If it feels heavy, you're doing too much.
- **Don't rewrite everything.** Only touch the fields/entries that changed this session.
- **Don't update MEMORY.md.** That's the auto-memory system's job for stable facts.
- **Don't write a session summary.** The decisions file captures what matters. The git log captures what changed in code.
- **Decisions need rationale.** "Use WKWebView" is not enough. "Use WKWebView — NSView subclass, fits existing SplitNode tree, no SwiftUI bridging needed" is.
- **Open questions need context.** "Handle keyboard focus" is not enough. "WKWebView captures keyboard input aggressively — Cmd+D/T/W may not fire when web pane is focused" is.
- **When in doubt, prune.** A 15-line decisions file that's all signal is better than a 50-line file with noise.
