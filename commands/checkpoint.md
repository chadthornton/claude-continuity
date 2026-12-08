---
name: checkpoint
description: Alias for /save quick — save decisions and progress mid-session, zero questions, session continues. Use when user says "checkpoint", "save progress", "save what we've decided", or "save state" mid-session.
allowed-tools: Agent, Read, Write, Edit, Bash, Glob, Skill
---

# Checkpoint → /save quick

`/checkpoint` is the old name for `/save quick`. Invoke the `claude-continuity:save` skill and follow its **Quick save** section: a subagent, zero questions, no status change, ends with continuity-save.
