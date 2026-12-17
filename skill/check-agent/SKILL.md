---
name: check-agent
description: Call the checkagent MCP tool check_me() right after a tool error and once before you say you are done.
---

Call `check_me()` with no arguments after a step that errored and once before finishing. It answers in 3 lines: the light, your odds vs the task's base rate, and a next move.

- green: keep going.
- amber: do the suggested move.
- red: stop patching; re-read the issue and reproduce the bug first.

Odds from other runs, not orders: if your own evidence disagrees, trust it.
