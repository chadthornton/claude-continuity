---
name: wrap-up
description: Alias for /save (full). Use when the user says "/wrap-up" or "wrap up". Saves the board; ending the session (relay, worktree sweep, close) is /close-up-shop.
---

# Wrap-Up → /save

`/wrap-up` is the old name for `/save`. Invoke the `claude-continuity:save` skill and follow it in full. Nothing else happens here: relaying work to new agents and clearing finished worktrees moved to `/relay`, which `/close-up-shop` runs when the session ends.

This folder still holds the scripts every caller uses by path: `continuity-save` and `worktree-sweep`.
