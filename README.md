# Check Agent

**A check-engine light for AI agents.**

**Live: https://check-agent-relate.vercel.app** -- drop your agent's log (Claude Code `.jsonl` or SWE-agent `.traj`) and see the step where it went wrong. Parsed in your browser; nothing is uploaded.

> Your agent didn't fail at step 40. It failed at step 4. It just didn't know yet.

Evals tell you *if* a coding agent failed. Check Agent tells you *where*. It merges 28,165 real SWE-agent runs on 620 tasks into Relate graphs, one per task, where runs that reach the same state share one node. Every edge carries a success rate computed from real outcomes. From that it finds each task's **wrong turn** (the state where winners and losers split), the **points of no return**, and a cross-task **atlas** of what winning runs do next. A live agent asks the atlas over MCP, mid-task: "I'm in this state. How did runs like me do, and what did the winners do next?"

No model touches a label, a state, an edge or a verdict. Every number is a count in a graph, with a 95% CI.

![landing page](docs/hero.jpg)

## Quickstart (2 minutes, no keys, no downloads)

```bash
git clone https://github.com/isthatananya/check-agent && cd check-agent
python -m pip install -r requirements.txt        # relate-db, numpy, scikit-learn, pytest
make demo                                         # or: python -m checkagent.demo
```

`make demo` opens the committed Relate stores, prints the counts and the early-warning table, runs two live checks, and serves the site at http://localhost:8765 (landing page + `explore.html`).

Check any partial run yourself:

```bash
python -m checkagent check --actions "search view edit!"
```
```
[AMBER]  after 3 steps: R0E1T0P0|edit|X1
  just edited source; not reproduced, source edited; last output was an error
  odds vs this task's base rate: -7.7 pts  (95% CI -9.7 pts .. -5.6 pts; 4657 runs, 355 tasks)
  what runs that got here did next (best first):
    create     -> R0E1T0P0|create|X0          +5.9 pts  ...
  avoid: edit -> R0E1T0P0|edit|X1  -11.9 pts  n=2176
  cypher: queries/09_check_me.cypher
```

Plug it into your own agent (Claude Code shown; any MCP host works, see [checkagent/mcp.md](checkagent/mcp.md)):

```bash
claude mcp add checkagent -- relate serve --mcp stdio --database "$(pwd)/data/atlas.rl" --read-only
cp -r skill/check-agent ~/.claude/skills/
```

The Relate CLI is needed only for the MCP server: `curl -sSfL https://relatedb.ai/install.sh | bash`.

## How we use Relate, and why

**Mode: single-file embedded `.rl` stores, committed to the repo.** No server, no account, no Docker.

| Store | What it holds | Why a separate file |
|---|---|---|
| `data/tasks/<task>.rl` (620) | `(:Task)`, `(:Run)-[:VISITS {step}]->(:State)`, `(:State)-[:NEXT]->(:State)`, `(:State)-[:WRONG_TURN]->(:Task)` | One small graph per task. Rates must never mix tasks, and a tiny store per job is exactly what Relate is built for. |
| `data/atlas.rl` | `(:Pattern)-[:SEEN_IN {adv}]->(:Task)`, `(:Pattern)-[:LEADS_TO]->(:Pattern)`, `(:Run)` | Cross-task lessons, built from the 496 train tasks only. This is what agents query. |
| `runs_tmp/<run>.rl` | one live run | Throwaway store per live job, merged append-only into the atlas when the run ends. |

The graph does the work, not storage. Python only loads raw facts (which run visited which state at which step). Everything else is Cypher inside Relate ([checkagent/cypher.py](checkagent/cypher.py), [checkagent/build_atlas.py](checkagent/build_atlas.py)):

- state and edge success rates with Wilson 95% CIs, advantage over the task's base rate
- `NEXT` edges derived from consecutive `VISITS`
- the `WRONG_TURN`: the state whose best and worst next steps (>= 5 runs each) split the most, kept only if their CIs don't overlap
- dead states: >= 10 runs reached it, under 5% resolved
- atlas effects: mean within-task advantage across tasks, with a CI over tasks
- the live check: [queries/09_check_me.cypher](queries/09_check_me.cypher) takes an agent's action history, walks the state grammar *inside Cypher* with `reduce`, finds the state in the atlas and returns the light plus the best next moves. The same statement runs from the CLI and over MCP; the CLI asserts that Cypher and the Python grammar agree.

**The loop.** Each live run gets its own throwaway `.rl`, then [checkagent/live.py](checkagent/live.py) merges it into the atlas append-only: a new `(:Run {source: 'live'})` and +1 counters on every pattern it touched. Merging twice is a no-op. Live counts are kept apart from the dataset statistics (`live_n`, `live_resolved`), so they are recorded but do not yet move the light; folding them in is future work. The atlas now holds 22,827 dataset runs plus 23 live Claude Code runs from the lift bench (`python -m checkagent.live count`).

**Named queries** judges can rerun, in [queries/](queries): wrong turn per task, top atlas states, within-task habits, what winners did next, routes that avoid a trap, points of no return, early warning at k, atlas overview, check-me.

```bash
relate query -d data/tasks/ByteInternet__pip-install-privates-20.rl --read-only < queries/01_wrong_turn.cypher
relate query -d data/atlas.rl --read-only < queries/03_behaviors.cypher
```

## The state grammar

Each agent step becomes one action: `search | view | create | edit | edit_test | run_repro | run_tests | submit | other`. Each run carries cumulative milestone flags: **R** reproduced the bug (a script errored before the first source edit), **E** edited source, **T** ran the test runner, **P** passing after the last edit, plus **X** (the step's output was an error).

State key = `R{r}E{e}T{t}P{p}|action|X{x}`, e.g. `R1E1T0P1|run_repro|X0`. There is no step index, so equivalent states from different runs merge. Deterministic regex rules, unit-tested on real trajectories ([checkagent/grammar.py](checkagent/grammar.py), [tests/](tests)).

## The confound, and within-task advantage

Hard tasks make agents both flail *and* fail, so "runs that did X failed more" mostly measures task difficulty. Every effect here is **within task**: a state's rate minus *that same task's* base rate, averaged over tasks. The early-warning metric is reported within task too (AUROC per task, then averaged), because pooled across tasks the task's own base rate alone already scores 0.75.

## Results

Data: `nebius/SWE-agent-trajectories`, tasks with >= 10 runs and >= 3 wins and >= 3 losses. 620 tasks, 28,165 runs. Seeded 80/20 task split: 496 train tasks (atlas), 124 held-out test tasks (all metrics). Within-task scores use 5-fold cross-fitting inside each task: a run is scored by a graph built without its fold. 95% CIs: cluster bootstrap over tasks (1,000 resamples).

**Early warning: tell winners from losers of the same task, from the first k steps** (AUROC within task; full table in [results/metrics.json](results/metrics.json)).

| Method | k = 3 | k = 5 | k = 10 |
|---|---|---|---|
| Task graph, path so far | 0.528 [0.508, 0.548] | 0.550 [0.519, 0.586] | **0.643 [0.602, 0.682]** |
| Task graph, current state | 0.539 [0.521, 0.558] | 0.552 [0.527, 0.579] | 0.598 [0.556, 0.642] |
| Atlas (cross-task, train tasks only) | 0.522 [0.505, 0.540] | 0.551 [0.520, 0.583] | 0.583 [0.545, 0.626] |
| Heuristics (steps, last error, edited before reproducing) | 0.525 [0.507, 0.542] | 0.537 [0.509, 0.562] | 0.574 [0.535, 0.607] |
| Bag of action types (logistic regression) | 0.533 [0.513, 0.554] | 0.542 [0.511, 0.575] | 0.550 [0.507, 0.591] |
| Model identity | 0.513 | 0.514 | 0.512 |
| Task base rate | 0.500 | 0.500 | 0.500 |

Honest reading: at 3 and 5 steps nothing separates same-task winners from losers well, the graph included; the CIs overlap. By 10 steps the task graph is clearly ahead (0.64 vs 0.57 for the best baseline). Pooled across tasks the graph scores 0.77, but the base rate alone scores 0.75, so that number is mostly task difficulty and we don't lead with it.

**Where runs are lost** ([results/headlines.json](results/headlines.json), held-out tasks):

- **9.7%** of all agent steps came after the run had already lost (past a state that under 5% of the task's other runs, >= 10, ever recovered from).
- The median doomed run crossed its point of no return at **step 5**, then kept going a median **13 more steps**.
- On the 33 held-out tasks with a wrong turn, **51.4%** of failed runs took the losing branch there, at a median step of 6.

**Kill doomed runs early** ([results/early_stop.json](results/early_stop.json)): stop a run when it enters a state that under X% of the task's other runs won from.

| Threshold | Steps saved | Tokens saved | Wins lost |
|---|---|---|---|
| 2% | 6.1% | 6.5% | 1.3% |
| 5% | 9.7% | 10.0% | 2.2% |
| 10% | 17.0% | 17.4% | 4.7% |

Within-task only. The cross-task atlas has just 3 dead patterns, so it saves almost nothing (< 0.3%): points of no return are task-specific.

**Habits, measured within task** (atlas, 496 train tasks; `queries/03_behaviors.cypher`):

| Habit | Effect on resolve rate | 95% CI | Tasks |
|---|---|---|---|
| After the last edit, a test or script came back clean | **+15.1 pts** | [+12.5, +17.7] | 442 |
| Edited a test file or a scratch script | +3.0 | [+0.6, +5.4] | 291 |
| Ran the test suite | +0.2 | [-4.5, +4.9] | 102 |
| Reproduced the bug before the first edit | **-4.4** | [-8.1, -0.6] | 158 |
| Submitted right after an error | -6.5 | [-11.2, -1.8] | 128 |
| Had an edit rejected for syntax errors | -9.2 | [-11.6, -6.8] | 448 |
| Never edited a source file | -37.6 | [-41.1, -34.1] | 192 |

A surprise we report as found: in this data, reproducing the bug before editing slightly *lowers* the odds within task. Verifying after the edit is what matters.

**Lift on a live agent** ([results/lift.json](results/lift.json), [bench/](bench)). 12 small Python repos, one real bug each, graded by hidden tests the agent never sees (each task validated: hidden test fails on the bug, passes on a reference fix). Claude Code (Haiku), headless, 30 max turns, one seed. Same prompt, same tools, the only difference is the Check Agent MCP + skill.

| | Resolved | Mean steps | Mean time |
|---|---|---|---|
| Without | 12 / 12 | 5.2 | 11 s |
| With Check Agent | 10 / 11 | 6.1 | 29 s |

**No lift measured.** The bench is at ceiling: both conditions solved nearly everything, so it cannot show a lift either way (paired difference -9.1 pts, 95% CI [-27.3, 0]). The 24th run (`wrap`, with) was cut short when the machine ran low on memory. The agent did call the atlas (2 checks per run, before its first edit and before finishing) and every run was merged into the atlas. A harder bench is the obvious next step; we did not tune tasks after seeing results.

## Explore

- `site/index.html`: the replay of a held-out failed run going red at step 4 next to a winning run of the same task, the task's state graph as a subway map, an Ask panel over saved Cypher queries, the results.
- `site/explore.html`: all 133 tasks with a wrong turn; click any station for its rate, CI, support, what runs did next and the Cypher; step through any run; atlas tables.
- Every number in `site/data/` is exported from the `.rl` files by `scripts/export_viewer.py`.

## Rebuild from scratch

```bash
make setup
hf download nebius/SWE-agent-trajectories --repo-type dataset --local-dir raw   # parquet shards to raw/data
make data      # parse them into work/ (task selection + state paths)
make graphs    # data/tasks/*.rl
make atlas     # data/atlas.rl
make eval      # results/*.json
make site      # site/data/*.json
make lift      # needs the claude CLI; appends live runs to the atlas
make test
```

## Limitations

- **Correlational.** A state with low odds is a warning, not a cause. Within-task comparison removes task difficulty, not every confound (an agent that is already confused both errors and fails).
- **Grammar choices.** States are coarse on purpose so runs merge; the regexes for "error" and "tests passed" are best effort.
- **SWE-agent specific.** The atlas is learned from SWE-agent runs (its tools, its models). Claude Code's tools are mapped onto the same actions; how well the lessons transfer is exactly what the lift bench was meant to test, and our bench was too easy to tell.
- **Early warning is weak early.** Within task, the first 3 to 5 steps carry little signal for any method we tried.
- Lift: one seed, 12 tasks, one model.

## Repo layout

```
checkagent/  grammar.py ingest.py build_task_graphs.py cypher.py build_atlas.py evaluate.py check.py live.py demo.py mcp.md
queries/     01..09 *.cypher
data/        atlas.rl  tasks/*.rl
results/     metrics.json early_stop.json headlines.json lift.json lift_runs.jsonl
site/        index.html explore.html cluster.js style.css data/
bench/       tasks.py run_lift.py transcripts/
skill/       check-agent/SKILL.md
tests/
```

Built for the Relate by Neo4j hackathon. Dataset: [nebius/SWE-agent-trajectories](https://huggingface.co/datasets/nebius/SWE-agent-trajectories).
