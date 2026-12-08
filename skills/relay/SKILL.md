---
name: relay
description: Hand a session's remaining steps to the next session — leave a mandate on the board and start new agents on it — and clear finished worktrees. Use when /close-up-shop runs it, when a CONTEXT HANDOFF notice says to, or when the user asks to "relay", "hand this to a new agent", "continue this in a new agent", "drop the {feature} mandate" or "clear finished worktrees". Runs after /save; it does not close this session (that is /close-up-shop).
---

# Relay

The end-of-session half of continuity: what `/save` leaves out because saving doesn't mean stopping. It turns clear next steps into a **mandate**, starts new agents on them, and clears worktrees whose work has landed.

The board must be current first. If this session's work isn't saved yet, run `/save` (full) before Step 1.

Paths: `<base>` is this skill's base directory. The scripts are `<base>/continuity-relay` and `<base>/../wrap-up/worktree-sweep`. Run each by its absolute path, not via `bash <script>`, which some worktree guards refuse.

## Which path

- **Closing** — `/close-up-shop` is running this. The session ends next, so it can't continue the work: relay without asking.
- **Context handoff** — a `CONTEXT HANDOFF` notice from the context-pressure hook, or the user said the session is ending for context. Same as closing, and a single not-done step is enough for a mandate.
- **Asked** — the user asked for a relay. If they named the features, relay those; otherwise ask once (Step 2).

## Step 1: Leave a Mandate

When the next steps are clear enough to hand over cold, write them down as a **mandate**: a commission for whichever session picks the work up next, now or days later. Check each feature this session worked on. Write one without asking when **all** of these hold for it:

- it has **2 or more** not-done steps (**1** on a context handoff);
- the first not-done step has no `gate:`;
- each step in the chain is concrete enough to act on cold: it names the file, command, or artifact to produce. "Polish the UI" or "clean things up" is not concrete, so the feature gets no mandate;
- its `owner` is absent or is this checkout.

The **chain** is the run of not-done steps from the first one up to, but not including, the first gated step. If no feature qualifies, skip to Step 4 without mentioning mandates.

Writing the mandate:

1. On the feature, set `mandate: {today}` and `in_progress: "Steps {first}–{last} per handoffs/{feature}.md"`. Leave `owner` unset: the session that takes the mandate claims it (continuity-relay sets it when it starts an agent).
2. Write `.continuity/handoffs/{feature}.md` in the relay shape:

```xml
<handoff>
<task>{feature}: steps {first} → {last}, one commit per step.</task>
<status>Done so far: {not-yet-pruned done steps, one line}.</status>
<first-action>
1. `git fetch -q origin && git switch -c {feature}-step-{first} origin/{default}` — this checkout may be stale.
2. Step {first}: {its text, with file paths}.
</first-action>
<stops>
- {each gated step in or right after the chain, with its gate}
- Anything these steps don't cover, a permission denial, or a check failing for an unclear reason: stop and ask. Don't route around it.
</stops>
<environment>
{Only the `gotchas` and `last_session.blind_spots` entries that touch the chain's files or tools; omit the rest. Add any peer session known to share a resource with this chain.}
</environment>
<verify>
{Per step: how to confirm it works.} After each step ships: mark it `done: true` and run /save. After the last step: clear `mandate`, `owner` and `in_progress`, then run /save.
</verify>
</handoff>
```

   Keep the branch exactly `{feature}-step-{first}` after `switch -c`: continuity-relay renames it to `{name}-step-{first}`, so two agents never cut the same branch. Don't save the mandate separately when agents will start: continuity-relay lands it with their owners in one commit.

3. **Hand over the branch with the board** (closing and context handoff). If this session's branch holds commits that aren't on `origin/{default}` and the chain builds on them, push the branch, and make the first action `git fetch -q origin && git switch {branch}` instead of cutting a new branch. Relay with `--detach` (Step 3) so the new worktree can take the branch.

If nothing will be relayed now (no spawner, the user chose not to, or Asked mode found nothing to relay), run `<base>/../wrap-up/continuity-save -m "continuity: mandate {features}"` and report per feature: `MANDATE: {feature} steps {first}–{last} left for the next session (say "drop the {feature} mandate" to remove)`.

## Step 2: Choose What to Relay

`command -v agent-spawn` fails → nothing is relayed: save the mandates as above and, on closing or a context handoff, end with the decision or action the user owes, never with "start a fresh session".

**At most four agents.** With more mandated features, relay the four this session worked on most and name the rest as left for the next session.

**Don't relay the same step twice.** If this checkout is a feature's `owner` because it was relayed here, and this session finished none of its steps, don't relay it: the step doesn't fit in one session, and another agent would stall on it the same way. Keep the mandate and say the step needs splitting.

- **Closing / context handoff:** relay every mandated feature within those limits. No question.
- **Asked, features not named:** ask once with AskUserQuestion. With one mandate: **"Continue {feature} steps {first}–{last} with a new agent now, or leave it for the next session?"** Options: **Continue with a new agent** / **Leave it for the next session**. With several: **"Which of these should new agents continue now?"** with `multiSelect: true`, one option per mandated feature (`{feature}: steps {first}–{last}`), four at most; selecting none leaves them all for the next session.

## Step 3: Start the Agents

```
<base>/continuity-relay [--detach] {feature} [{feature}…]
```

Run it once for all chosen features (from anywhere in this checkout). It picks each agent's name (`{feature}-{N}`), sets `owner`, renames the handoff's branch, then lands the board on `origin/{default}` with `continuity-save --land` — even in a project that hasn't opted in to landing — and only then runs `agent-spawn {name} --prompt "/startup"` per feature. The new session opens already running `/startup`, finds the feature whose `owner` is its checkout name, and resumes from the handoff. Don't message it afterwards: a cross-session message can sit waiting for approval, and the handoff already carries everything.

Report its output lines as-is: `RELAY: …` / `MANDATE: … didn't start`, each followed by its own `Open it: …` line (each agent opens somewhere different), and `Check on them: agent-spawn status`. By exit status:

- **0** — every agent started.
- **1** — some didn't start. It already took their `owner` back and kept their mandates; their `Open it:` line starts one by hand (that asks the user to take the mandate, since nothing owns it now).
- **2** — `NOT RELAYED`: the board didn't reach `origin/{default}`, so no agent started (an agent cut from there would start cold). On `CONFLICT`, resolve as `/save` Step 6 says (`git restore --source=origin/{default} -- .continuity`, re-apply this session's edits, `continuity-save --resolve`), then run continuity-relay again. Offline or rejected: report the line; the mandates stay for the next session.
- **3** — refused (no spawner, a feature without a mandate or handoff, owned by another checkout, more than four): report the line.

## Step 4: Clear Finished Worktrees

Closing, or when the user asks. Agent worktrees (subagents, relays, spawned sessions) each hold a full checkout, often with its own `node_modules`, and nothing removes them once their work has landed. Run:

```
<base>/../wrap-up/worktree-sweep
```

It prints one `<path>\t<reason>` line per worktree under `.claude/worktrees/` that is finished: no uncommitted changes, every commit on a remote, no live session working in it, and not held by another running session's lock. Worktrees locked by this session (its own subagents) and locks whose process has died count as finished. A worktree whose folder is already gone but whose Muxy 2 sidebar entry is left is listed too.

- **Prints nothing** → skip this step without mentioning it.
- **Prints lines** → ask once with AskUserQuestion: **"Remove {N} finished worktree(s): {names}? Their folders are deleted; commits stay on the remote."** Options: **Remove them** / **Keep them**. When an orchestrator relayed the close (Chad may not be watching this session), skip the question and leave them.

On yes, run `worktree-sweep --remove` and report its `REMOVED` / `KEPT` / `FORGOT` lines. A folder Muxy 2 holds is cleared through `agent-spawn done`, which also ends its terminals and removes its sidebar entry and local branch; if done refuses, the line says why. Remove only what the script listed, and leave any worktree it didn't list for the user to decide.

## Dropping a mandate

When the user asks to drop one, remove `mandate` and `in_progress` from the feature, delete `.continuity/handoffs/{feature}.md` (or a legacy `handoff.md`), and run continuity-save.
