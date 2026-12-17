# Good first issues (drafts)

Drafts only. Nothing here has been filed on GitHub. Each one is scoped to a day or less and has a test you can point at.

## Adapters

### 1. OpenHands adapter
Parse OpenHands event-stream JSON into `Step`s. Map `CmdRunAction`, `FileReadAction`, `FileEditAction` and `AgentFinishAction` onto the nine actions per [TEMPLATE.md](../checkagent/adapters/TEMPLATE.md).
Done when: a synthetic fixture in `tests/fixtures/` and a test pinning its tokens pass; `python -m checkagent report <fixture>` prints a row.

### 2. Aider adapter
Aider writes `.aider.chat.history.md`. Map edit blocks to `edit` or `edit_test`, `/run` and `/test` to `run_repro` or `run_tests`. Errors come from the command output that follows.
Done when: fixture plus pinned-token test.

### 3. Codex CLI adapter
Parse Codex CLI session JSONL (`exec_command`, `apply_patch`). A failed patch counts as an errored `edit`.
Done when: fixture plus pinned-token test.

### 4. SWE-agent 1.x `.traj` with function calling
Newer SWE-agent trajectories store tool calls as `tool_calls` instead of a command string. Extend `steps_from_obj` in `swe_agent.py`.
Done when: a fixture in the new format parses to the same tokens as its old-format twin.

### 5. `detect()` for logs that are a JSON array, not JSONL
Some exporters write one JSON array. `claude_code.py` and `swe_agent.py` should both accept it.
Done when: a test feeds the same events as an array and as JSONL and gets identical steps.

## Rules

### 6. CA006 test-skip: editing a test so it passes
Fires when an `edit_test` touches a file under `tests/` after a failing `run_tests`, and the next run passes. Write it, run `rules eval`, and commit the result whatever it shows.
Done when: rule file, two unit tests, updated `rules/RESULTS.md`.

### 7. CA007 revert loop
Fires when the same target is edited, then errors, then edited back (detect via repeated `error_sig` on one target), 2 times.
Done when: rule file, unit tests, `RESULTS.md`.

### 8. CA005 with a better control
CA005 compares submitting runs with runs that include ones that never submitted. Add an optional `CONTROL = "submitted"` attribute that limits the comparison group to runs that also submitted, and support it in `checkagent/rules.py`.
Done when: the gate respects `CONTROL`; a test with a toy dataset shows the difference; `RESULTS.md` regenerated.

### 9. Rule firing position in `RESULTS.md`
Add the median step at which each rule first fires (train and held-out) to `results/rules.json` and the table.
Done when: new columns, no other numbers change.

## Docs

### 10. Worked example: reading a `check_me` answer
A short doc that walks through one real answer field by field (light, state, adv_vs_base, support, best_next, avoid, rules_hit, cypher) and how an agent should act on each.
Done when: `docs/check_me.md` linked from the README.

### 11. Cypher cookbook
Five more named queries in `queries/` with a header comment each: e.g. states where `run_tests` helps most, tasks with the most dead states, the longest path that still resolved.
Done when: each query runs against a committed store (add a smoke test that executes it).

### 12. State grammar explainer with diagrams
A diagram of how milestone flags change across a run, using one real SWE-agent trajectory from `data/paths.parquet`.
Done when: `docs/grammar.md` with the diagram as SVG or Mermaid.

### 13. MCP setup for other hosts
`checkagent/mcp.md` covers Claude Code. Add tested config snippets for Cursor, Windsurf and the MCP Inspector.
Done when: each snippet notes the version it was tested with.

## Tests

### 14. Property test: `report` lights agree with `check_me`
For random token sequences, the light at the last step from `report.AtlasLights` must equal `tools.check_me(steps)['state_light']`.
Done when: a hypothesis or seeded-random test with 200 cases passes.

### 15. Grammar fuzzing
Feed random SWE-agent command strings to `grammar.Walker` and assert it never raises and always returns one of the nine actions.
Done when: the test runs in under 5 seconds.

### 16. Windows path handling in `relative_target`
Add cases for UNC paths, drive-relative paths and mixed separators.
Done when: tests pass on Windows and Linux.

### 17. `install claude-code --dry-run` snapshot test
Pin the exact command `install` would run, with a fake `CLAUDE_CONFIG_DIR`, so changes to the install line are deliberate.
Done when: test plus a fixture with the expected command.

## Tooling

### 18. `report --format csv`
One row per run: file, agent, steps, first red step, rules hit, wasted steps.
Done when: the CSV opens in a spreadsheet and a test pins the header.

### 19. `report` HTML output
A single static HTML file with one row of colored dots per run (one dot per step). No JS framework.
Done when: `--format html` writes a file; a test checks it contains one row per run.
