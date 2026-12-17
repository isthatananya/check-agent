# Roadmap

v1 (this release): MCP server with three tools, adapters for SWE-agent and Claude Code, a data-gated rulebook, `report`, a process reward, a second lift bench.

v2 candidates. Each one should ship with a measured result, null or not.

## Recovery gym
Start RL episodes from wrong-turn states instead of from the beginning. The graphs already say where runs split; a gym that drops a policy at the junction, with the repo in that state, trains exactly the decision that matters. Needs: replaying a trajectory prefix into a live environment (SWE-bench images), and a way to check the restored state matches.

## Open atlas, opt-in, with a leaderboard
Let users contribute their own runs (step tokens and outcomes only, never code) to a shared atlas, and publish per-agent numbers: share of steps after the point of no return, rule hit rates, early-warning AUROC. Needs: a contribution format, de-duplication, a privacy review, and a way to keep contributed counts apart from the dataset counts, as `live_n` does now.

## Learned state merging
States are hand-written today (milestones plus last action). Learn the merge instead, automaton-style: merge two states when their future outcome distributions are indistinguishable (a test with a CI, not a model), split when they differ. Success measure: higher held-out early-warning AUROC at k = 5 without losing merge rate.

## Backtracking from the wrong turn
When `check_me` says red, give the agent a concrete way back: the last state on the winning branch, and the steps that undo the difference (revert the edit, rerun the repro). Measure with the lift bench: does backtracking beat continuing?

## Local learning from your own runs
Fold `live_n` into the light for the user's own agent and repos, with a separate local store, so the light adapts to one agent's habits. Report how many local runs it takes before local counts beat the atlas.

## Hard stops on runaway sessions
A `report --watch` or hook mode that stops a session when it enters a state with under X% recovery and enough support, the early-stopping table applied live. Opt-in, with the threshold and the expected cost (wins lost) shown before it is turned on.

## Smaller items
- A harder live bench: Haiku solved every task we wrote (`results/lift_v2.json`). SWE-bench Verified tasks run in containers are the obvious next step.
- More adapters: OpenHands, Aider, Cursor agent logs, Codex CLI.
- CA005 needs a control limited to runs that submitted.
