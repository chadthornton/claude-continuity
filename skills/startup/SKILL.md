---
name: startup
description: Use when starting a new session on a project with a .continuity/ directory. Renders a feature dashboard, asks what mode and area to work on, loads relevant decisions, and hands off a focused brief. Also use when user says "what should I work on", "start session", "show me the board", or "triage".
allowed-tools: Agent, Read, Bash, Glob, AskUserQuestion
---

# Startup Triage

Render a project dashboard and guide the user into a focused work session. Runs as a subagent to protect the main session's context budget.

## Prerequisites

The project must have a `.continuity/` directory. Check for `.continuity/feature-status.yml` in the current working directory. If it doesn't exist, suggest running `/continuity-init` to set one up.

## Flow

### Step 1: Gather State

Run exactly one command, with nothing added before or after it:

```bash
<this skill's base directory>/continuity-state
```

It prints everything this skill needs: an identity line (`checkout: <name>  branch: <branch>`), a `board:` line, then the sections `feature-status.yml`, `waiting`, `handoffs`, `last-activity.txt`, `git log` and `uncommitted`. Don't gather state with your own shell commands. A relayed agent that composes a compound command stalls on a permission prompt before it does anything.

- **Board line.** `board: local` means this checkout is current. `board: origin/<default> (N continuity commit(s) behind)` means another session landed continuity since this checkout was cut; the script already read the board from origin. Put one line at the top of whatever you show: "Board read from origin/<default> — this checkout is N continuity commit(s) behind." Don't pull or modify the checkout; /save syncs before editing.
- **Other `.continuity/` files.** To read a handoff or decisions file later, run `<this skill's base directory>/continuity-state show <path under .continuity/>`, e.g. `show decisions/importer.md`. It reads from the same source as the board. Run each `show` as its own call, with nothing chained before or after it.
- **This checkout's name** is the `checkout:` value. Ownership checks below use it.
- **A feature's handoff** is `handoffs/{feature}.md`. Older boards may have a single `handoff.md` instead; count it as this feature's only when the feature has no file of its own AND the legacy file's `<task>` names the feature. Several relayed agents can run at once, and each reads only its own feature's handoff.

If the SessionStart context contains a **CONTINUITY NOT LANDED** notice, relay it in one line at the top of the output: those commits live only on a local branch and aren't on this board.

### Step 1b: Check Ownership

A feature carries `owner: <worktree-name>` when its chain of steps was relayed to another agent. This checkout's name is the `checkout:` value from Step 1.

- **`owner` set and different from this checkout's name, but the feature is in the `waiting` section with `session: ended`** → that agent stopped on a question for the user and is gone, so nobody holds the feature. Don't call it owned and don't skip it: Step 3b offers it. Any other `session:` value leaves it owned, by the next rule; Step 3b still shows the question.
- **`owner` set and different from this checkout's name** (otherwise) → the chain belongs to another agent. Open the output with one line: `{feature} is owned by {owner} — {in_progress}. Not resuming it here; say "take over {feature}" if that agent is gone.` Skip Fast Resume and Resumed Session for that feature and run the **Next Session Flow**, marking its dashboard row and option `(owned by {owner})`.
- **`owner` equal to this checkout's name, with work left** (the feature has `in_progress` or a handoff) → this checkout was handed that feature, usually by a relay that started it with `/startup`. Go straight to the **Fast Resume Flow** for it, whatever `last_session` says, and ignore features owned by other checkouts. If this checkout owns several such features, resume the one with the most recent `mandate` date and mark the others `(yours, waiting)` in one line. An owned feature with no `in_progress` and no handoff is finished work: continue normally.
- **`owner` absent** → continue normally.
- **`away` set on a feature** → `/away` handed it to a cloud session, so treat it like a feature owned elsewhere. Open the output with one line: `☁ {feature} — in the cloud since {away.since} ({away.url}). Run /back in the session that sent it, or in the worktree on branch {away.branch}.` Skip Fast Resume and Resumed Session for it, and mark its dashboard row `(in the cloud)`.

### Step 1c: Offer a Waiting Mandate

A feature carries `mandate: <date>` when a past /relay left its next steps as a commission for whichever session comes next. If a feature has `mandate` and **no `owner`**, it leads the output whatever its age. If several do, take the most recent `mandate` date and mark the others `(mandate waiting)` on the board.

Read that feature's handoff with `<this skill's base directory>/continuity-state show handoffs/{feature}.md` (it reads from origin when the board is stale; fall back to `show handoff.md`) and show:

> **Commissioned:** {feature} steps {first}–{last} (left {mandate date})
>
> First action: {the handoff's `<first-action>`, condensed}
>
> Stops: {the `<stops>` lines}
>
> Environment: {the `<environment>` lines, if any}

If the mandate is more than 3 days old, add: `Left {N} days ago — check git log --oneline -10 for work that may have moved since.`

Then ask with AskUserQuestion: **"Take the {feature} mandate?"** Options: **Take it** / **Not now** / **Drop it**.

- **Take it** → claim it before any work starts:
  1. If the board is stale, sync `.continuity/` from origin first, the same way /save's Step 0 does.
  2. Set `owner` to this checkout's name (the `checkout:` value from Step 1) on the feature.
  3. Run `<this skill's base directory>/../wrap-up/continuity-save -m "continuity: {checkout} takes the {feature} mandate"`.
  4. If it reports `CONFLICT`, another session claimed the mandate first. Say so and show the board. If it reports `SAVED LOCALLY` or `SAVED ON BRANCH ONLY`, the claim hasn't reached origin, so other checkouts still see the mandate as unclaimed. Put one line in the brief: `Claimed in this checkout only — other checkouts can still take it until continuity reaches origin/{default}.`
  5. Otherwise, compose the Fast Resume brief for this feature and stop.
- **Not now** → continue to Step 2 as usual, with that feature's row marked `(mandate waiting)`. The mandate stays for a later session.
- **Drop it** → remove `mandate` and `in_progress` from the feature, delete its handoff (`.continuity/handoffs/{feature}.md`, or a legacy `.continuity/handoff.md`), run continuity-save as above with `-m "continuity: drop the {feature} mandate"`, then continue to Step 2.

A mandate with an `owner` is not offered here. Step 1b already shows it as owned when the owner is another checkout, and it resumes normally when the owner is this one.

### Step 2: Detect Re-entry Mode

Determine which of three modes applies. This shapes the entire flow.

**Compute the mode from signals (check in this order):**

An `in_progress` feature owned by another checkout (Step 1b), or carrying a mandate the user answered **Not now** or **Drop it** to (Step 1c), counts as not set here. So does one in the `waiting` section, whoever owns it: its next step is the user's, so Step 3b handles it and not a resume.

1. If `in_progress` is set AND `last_session.date` is today or yesterday AND (that feature's handoff exists OR uncommitted changes) → **fast resume**
2. If `in_progress` is set, OR (uncommitted changes exist AND last session < 3 days ago) → **resumed session**
3. If `last_session.date` is null or ≥ 3 days ago → **cold return**
4. Otherwise (recent session, clean stop) → **next session**

Then jump to the matching flow below.

---

### Fast Resume Flow

**Triggers when ALL of these are true:**
- `in_progress` is set in feature-status.yml
- `last_session.date` is today or yesterday
- The feature's handoff exists OR there are uncommitted changes (Step 1's `uncommitted` section)

The user was just here and left mid-stream. Don't show a dashboard. Don't ask questions. Get them back to work immediately.

1. If Step 1 listed the feature's handoff, read it with `continuity-state show handoffs/{feature}.md` (or `show handoff.md` for a legacy one); its `<first-action>` block has the next step
2. Read `decisions/{feature}.md` for the in-progress feature
3. Read the `next_steps` list from feature-status.yml for the in-progress feature
4. Compose a single brief:

> Resuming **{feature}**. Last: {last_session.summary}. Next: {first action from handoff, or first not-done next_step}.
>
> Key decisions: {1-2 most recent from decisions file}
>
> Already ruled out: {`## Ruled out` items from the decisions file, if any}
>
> Watch out for: {blind spots from last_session.blind_spots, if any}
>
> Say "board" if you want the full dashboard instead.

**Gated steps.** A step may carry `gate: approval` (needs the user's explicit go-ahead) or `gate: "decision: <question>"` (blocked on that choice). Wherever steps appear — the Next line, progress lists, the Step 6 brief — render a gated step as `{step} ⛔ needs approval` or `{step} ⛔ decide: {question}`. If the next not-done step is gated, the Next line ends with: `— stop and ask before starting it.`

The **Already ruled out** line matters most here: you left mid-stream, often one step from re-attempting the very dead end you just hit. Include it whenever the feature's decisions file has a `## Ruled out` section; omit the line if it's empty.

That's it. No AskUserQuestion. No mode selection. The "board" escape hatch is a plain text instruction, not a prompt — the user types it if they want it, otherwise work begins immediately.

**If Fast Resume conditions are NOT all met**, fall through to the Resumed Session Flow below.

---

### Resumed Session Flow

The user was recently here but conditions for Fast Resume aren't fully met (e.g., clean stop with `in_progress` set but no handoff or uncommitted changes). Still minimize friction.

**Skip the dashboard entirely.** Show the in-progress feature, its status, and progress through `next_steps`.

If `next_steps` contains objects with `done` fields, show a progress display:

> Picking up **standalone-app** (step 3 of 7). Steps 1–2 are done:
> ~~1. Create AppKit app target~~
> ~~2. Wire up WKWebView~~
> **3. Add dual-render toggle** ← you're here
> 4. Test with sample markdown
> 5. Hook up menu bar controls
> ...

If `next_steps` contains plain strings (no `done` field), show the full list as-is — progress tracking isn't available, but the list still provides direction. Present the first item as "Top priority" and the rest as a numbered list.

Use AskUserQuestion:
- **Continue here** — load the relevant `decisions/{feature}.md`, compose a brief with remaining steps only, plus an **Already ruled out** line if that file has a `## Ruled out` section. Done.
- **No, show me the board** — proceed to the Next Session Flow (Step 3 onward).

---

### Next Session Flow

Recent work, clean stop. Light triage — show the board, make a recommendation, get going.

#### Step 3: Render Dashboard

Print the feature status as a formatted table.

**If any feature has a `phase` field**, sort features by phase ascending (features without a phase sort after phased features) and include a `#` column:

```
  Project Name — Session Start

  FEATURE AREAS
  ┌───┬────────────────────┬───────────┬──────────────────────────┐
  │ # │ Area               │ Status    │ Next move                │
  ├───┼────────────────────┼───────────┼──────────────────────────┤
  │ 1 │ standalone-app     │ building  │ Dual-render toggle       │
  │ 2 │ settled-detection  │ planned   │ Auto-detect settled      │
  │ 3 │ chat-layout        │ planned   │ Chat timeline + input    │
  │ 4 │ pattern-polish     │ planned   │ Permissions, collapsing  │
  └───┴────────────────────┴───────────┴──────────────────────────┘
```

**If no features have `phase`**, render without the `#` column (today's format):

```
  Project Name — Session Start

  FEATURE AREAS
  ┌────────────────┬───────────┬────────────────────┐
  │ Area           │ Status    │ Next move          │
  ├────────────────┼───────────┼────────────────────┤
  │ Canvas Types   │ exploring │ WebKit prototype   │
  │ Sidebar        │ exploring │ File browser       │
  │ Tab/Splits     │ parked    │ Keyboard nav       │
  └────────────────┴───────────┴────────────────────┘
```

Read the feature names, statuses, and next moves from `feature-status.yml`. Adapt the table to whatever features exist — don't hardcode any project's features.

If there is a `workflows` section in the YAML, render a second table:

```
  WORKFLOWS
  ┌────────────────────┬─────────────┬────────────────────────┐
  │ Workflow           │ Last run    │ Trigger                │
  ├────────────────────┼─────────────┼────────────────────────┤
  │ Permission Audit   │ 3d ago      │ Weekly or after drift  │
  │ Tool Usage Review  │ never       │ 500+ new log entries   │
  └────────────────────┴─────────────┴────────────────────────┘
```

In a Resumed Session flow, which shows no dashboard, add one line when `waiting` isn't `(none)`: `Also waiting on you: {features}. Say "board" to answer.`

#### Step 3b: Waiting On You

The `waiting` section lists features where a past session stopped on a question for the user. If it is `(none)`, skip this step. Otherwise print a block **above** the table, features in the section's order, then the table, then ask:

> **Waiting on you**
> **{feature}** ({N} days)
> 1. {each `asks:` question, in full, without the `decision:` prefix; for `approval`, "Approve: {step}"}
>
> *+{n} more features stop on a step that needs you* (from the section's last line; omit when it has none)

- `session: running` → add `Open now: {name and folder}.` Someone is at work on it there, and the question is answered there; a resumed copy would split the conversation. Don't offer this feature below.
- `late:` → the user said more after that save, so the board's question may be out of date. Run `continuity-state late {feature}` before printing the block, and print the question as that exchange left it, with `(updated from the conversation)`.
- `owner:` is another checkout and `session:` is `no transcript here` or `unknown` → add `Held by {owner}; can't tell from here whether it is still working.` Say the same in the **Answer here** option, since answering takes the feature over.

Then ask with AskUserQuestion. With one feature to offer: **"{feature}: answer now?"** Options: **Answer here** / **Reopen the conversation** (only when the feature has a `reopen:` line) / **Not now**. With two or three: first **"Which do you want to pick up?"**, one option per feature plus **Not now**, then the first question for the one picked.

- **Answer here** (the default) →
  1. Read `continuity-state show decisions/{feature}.md` and give the recommendation and the argument so far in two or three lines. Ask all of the feature's questions together, each with its real choices and the recommended one first.
  2. Record the answers before any work starts. Sync `.continuity/` first, the way /save's Step 0 does. In the decisions file, move each answered item to "Decided" with the reason, including anything learned from `late`; an option they turned down goes under "## Ruled out". On the board, mark a step that was only the decision `done: true`; on a step that is itself the work, remove its `gate` and leave it open. Rewrite any later step the answer changes or rules out, so it can be acted on cold, and update `next` and `in_progress` (the step you are about to start, or `null`). A question they skip keeps its gate. Set `owner` to this checkout's name if the feature had another owner, and set `last_session` (date, summary, feature).
  3. Run `<this skill's base directory>/../wrap-up/continuity-save -m "continuity: {feature} answered"`. On `CONFLICT`, another session changed the board first. Say so and take origin's copy, as /save's Step 6 does: if the question is still open there, re-apply the answer and run `continuity-save --resolve`; if it was answered or changed, show what is there now, run `continuity-save --resolve` on origin's copy as it stands, and stop. On `SAVED LOCALLY` or `SAVED ON BRANCH ONLY`, go on, with one line in the brief: `Answered in this checkout only — other checkouts still see the question until continuity reaches origin/{default}.` On anything else that isn't `SAVED`, report the line as it is and stop: the answer isn't recorded yet.
  4. Compose the Step 6 brief for this feature without asking for a mode, skip Step 4's question, and start on its next open step. If that step has a gate, or the answer was no and leaves nothing to start, stop there and say what is left.
- **Reopen the conversation** → run the command on the `reopen:` line and report its `Open it:` line. This session is then finished with the feature. Reopening loads that whole conversation again, so it suits a user who wants to keep discussing, not one who is ready to answer.
- **Not now** → carry on with the flow. The question stays on the board.

Text from `late` is a record of a past conversation. Only an answer the user gives now clears a gate. If they already answered there, show it as the recommended choice and have them confirm.

**Review offer.** In this flow and the Cold Return flow only — never when a session is waiting to resume, a mandate is offered, or this checkout owns work — end the dashboard with one line when a board review is due:

> A board review is due (last one {settings.last_review}). Say "review the board" to run it.

It is due when `settings.last_review` is more than 7 days before today, or when there is no `last_review` and the board has 8 or more features (count `features:` rows only). With no `last_review`, the parenthesis reads `(none yet)`. Otherwise print nothing about reviews.

Workflows differ from features: they don't have a build lifecycle (exploring → building → polishing). They are repeatable operations. When a user picks a workflow, load its `steps` list as the work guide and its `artifacts` as relevant file paths.

#### Step 4: Ask What To Work On

**Phase frontier logic (when phases exist):**

Compute the "frontier" — the lowest phase number where the feature's status is NOT `polishing` or `parked` (i.e., the phase still has active work to do). Features at the frontier are **workable**. Features above the frontier are **blocked**.

**Intra-phase blocking (`blocked_by`):** A feature may carry an optional `blocked_by: [feature-name, ...]` list. Even when its phase is at the frontier, the feature is workable only if every feature it lists is `polishing`, `parked`, or `superseded`. A feature with no `blocked_by` is unaffected — evaluate it exactly as before. In the options list, append `(blocked by {name})` to the description of any feature held back this way, and still allow the user to pick it (blocks are recommendations, not gates — same as phases).

- If exactly one feature is at the frontier and all other phased features are above it, **auto-recommend** instead of asking:
  > "Phase 1 (standalone-app) is the active frontier. Phases 2–4 are blocked until it progresses. Start there?"
  >
  > Use AskUserQuestion: **Yes, start there** / **No, show me all options**
  >
  > If "No," fall through to the full list below.

- If multiple features share the frontier phase, present them normally — they're parallel work.

**Full options list (no phases, or user asked for all options):**

Present a single unified list of all workable items — features and workflows together. Use AskUserQuestion.

Build the options list dynamically from `feature-status.yml`:
- Each feature becomes an option: **"{name}"** with description "{status} — {next}"
- If phases exist and a feature is above the frontier, append `(blocked by phase {N})` to the description
- Each workflow becomes an option: **"{name}"** with description "Workflow — {summary}" (append "last run: {last_run}" or "never run" if available)
- Add **"Brainstorm / explore"** as a final catch-all option

The user can always pick a blocked feature — phases are recommendations, not gates.

#### Step 5: Load Context For Chosen Work

Once the user picks, determine whether it's a feature or a workflow:

**If feature:** Ask what mode feels right (Build / Polish / Harden). Then load `decisions/{feature}.md` and compose the brief.

**If workflow:** Skip the mode question — workflows have their own steps. Load the workflow's `steps` list as a numbered action plan, and `artifacts` as relevant file paths. Load `decisions/{workflow-name}.md` if it exists.

#### Step 6: Load Decisions and Compose Brief

Read the decisions file with `<this skill's base directory>/continuity-state show decisions/{chosen-feature}.md` if a feature was selected.

Compose a focused brief (~500 tokens max) containing:

1. **What the user chose** — mode and area
2. **Current status** — from the YAML
3. **Next steps** — if the feature has `next_steps` in the YAML, display them as a numbered list. If steps have `done` fields, show only the remaining (not-done) steps. If no `next_steps` exist, fall back to the `next` field.
4. **Key decisions** — from the "Decided" section, so the main Claude works within established choices. If the file has a `## Ruled out` section, include those lines too (as "Already ruled out: …") — they stop the main Claude from re-attempting a known dead end, which is the single most expensive rediscovery.
5. **Open questions** — from the "Open" section, so the main Claude is aware of unresolved issues. If items carry `[decision]`/`[task]` markers, lead with `[decision]` items (they gate building) and list `[task]` items after. Unmarked items render as before.
6. **Blind spots** — if `last_session.blind_spots` exists in the YAML, include them. These are things the previous Claude flagged as easy to miss. Present them as a short "Watch out for:" list. These are high-signal — the previous instance specifically identified them as things the next Claude would likely overlook.
7. **Contextual flags** — use your judgment. If an open question is directly relevant to the chosen work, flag it. If a past decision might need revisiting given the chosen mode, mention it. If nothing needs flagging, say nothing. Be a thoughtful project manager, not a checklist.
8. **Relevant file paths** — if you can infer them from the decisions or YAML

#### Step 7: Return Brief

Output the brief as your final response. The main session will receive this as context to begin working.

---

### Cold Return Flow

It's been a while. The user needs orientation, not just a menu.

#### Step 3c: Render Dashboard

Same as Next Session Flow Steps 3 and 3b (the Waiting on you block and its question, then the phase-aware table). But before asking what to work on, add a "Since you've been away" block:

> **Since you've been away** (last session: Mar 10)
> - Last session worked on **standalone-app**: "Got WKWebView rendering, dual-mode toggle wired up"
> - Recent commits: `a1b2c3d Add dual render toggle`, `e4f5g6h Fix WebKit content sizing`
> - Open questions still hanging: "How to handle keyboard focus when WebView is active"
> - Not yet specified (fog): "Rate-limit strategy for batch moves — can't size until multi-select lands"
> - Gotchas to remember: "Test harness needs `CI=1`; auth always routes through the gateway service"

Pull this from:
- `last_session.summary` and `last_session.feature` in the YAML
- Step 1's `git log` section
- The "Open" section of `decisions/{last_session.feature}.md` if it exists
- The "Not yet specified" section of that decisions file, if present (show the first 1-2 items; skip the line entirely if the section is absent or empty)
- The top-level `gotchas` list in `feature-status.yml`, if present and non-empty (durable project facts worth reloading after time away). Load this **only** in cold return — the other modes skip it to protect the budget.

#### Step 4c: Ask What To Work On

Use AskUserQuestion with options:
- **Pick an area** — proceeds to the normal Step 4 options list (phase-aware)
- **Refresher on {last_session.feature}** — loads that feature's decisions file, summarizes decided + open items, then proceeds to normal pick flow
- If another feature is at the frontier and differs from last session's feature, offer: **Refresher on {frontier feature}**

After the refresher (if chosen), proceed to Step 4's normal options list.

Then continue with Steps 5–7 as in the Next Session Flow.

---

## Edge Cases

### No .continuity/ directory
The project hasn't been initialized. Tell the user:
> "This project doesn't have continuity tracking set up yet. Run `/continuity-init` to create a `.continuity/` directory with your feature areas. It takes about a minute."

Don't proceed with the triage flow — there's nothing to show.

### Fresh init — all features are "planned" with empty decisions
This is normal for a new project. Show the dashboard (even if everything says "planned"), skip the contextual flags (there's no history to reference). If phases exist and there's a clear phase 1, auto-recommend it. Otherwise narrate briefly:
> "Fresh project — no history yet. Everything is in the planning stage. What feels right to start with?"

### feature-status.yml exists but has no features
The file was created but never populated. Suggest:
> "Your `.continuity/feature-status.yml` exists but has no feature areas defined. Want to add some now, or run `/continuity-init` to set them up interactively?"

### Decisions file missing for chosen feature
The user picks a feature area but `decisions/{feature}.md` doesn't exist yet. That's fine — create it during wrap-up. For now, compose the brief without decision context and note:
> "No decision history for this area yet — starting fresh."

### last-activity.txt is stale but no uncommitted changes
The wrap-up didn't run last time, but the user committed their work or it was a brainstorm session with no code changes. Don't alarm — just note it lightly:
> "Last session didn't run wrap-up, but no uncommitted changes detected. Decisions from that session may not be captured."

### Multiple signals of mid-stream work
`in_progress` is set AND there are uncommitted changes AND last-activity.txt shows recent file touches. Present all the signals together rather than asking about each one:
> "Looks like you were mid-stream on [task]. There are uncommitted changes in [files], and last session touched [other files]. Pick up where you left off?"

### User invokes startup but clearly just wants to ask a quick question
If the user's message includes a specific question alongside "startup" or "what should I work on," use judgment. They might want the triage, or they might want to skip it and just ask their question. When in doubt, offer:
> "Want to run the full triage, or just dive in?"

### Mixed phase and non-phase features
Some features have `phase`, others don't. Sort phased features first (by phase number), then non-phased features after. Non-phased features are always workable — they're outside the phase sequence.

## Guidelines

- Keep the dashboard clean and scannable. No prose in the table.
- Keep the brief concise. The main session doesn't need the full decision history — just what's relevant to the chosen work.
- The contextual flags should be 0-2 sentences. If you're writing more, you're over-thinking it.
- If `feature-status.yml` is empty or missing features, that's fine — just show what's there and suggest the user add features during wrap-up.
- The work modes are about *energy and intent*, not strict categories. Don't gatekeep — if someone picks "Build" but the conversation drifts into brainstorming, that's fine.
- The three re-entry modes should feel natural, not mechanical. Don't announce "Detected: cold return mode." Just adapt the flow.
