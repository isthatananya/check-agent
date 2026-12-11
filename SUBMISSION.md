# Check Agent: Devpost submission

**Live site:** https://check-agent-relate.vercel.app
**Repo:** https://github.com/isthatananya/check-agent

**Tagline:** A check-engine light for AI agents. Evals tell you if. Check Agent tells you where.

## Inspiration

Coding agents fail a lot, and when they do, all you get is a red X at the end of a 40-step transcript. But reading failed runs, the run was usually lost long before the end: an edit that never went through, a submit before anything worked. Your agent didn't fail at step 40. It failed at step 4. It just didn't know yet. We wanted a graph that knows.

## What it does

Check Agent takes 28,165 real SWE-agent runs on 620 tasks and turns each task into a Relate graph where runs that reach the same state share one node. Every node and edge carries a success rate from real outcomes, with a 95% CI. From that:

- **Wrong turn:** for each task, the state where winning and losing runs split, written into the graph as a `WRONG_TURN` relationship only when the confidence intervals don't overlap (133 tasks have one).
- **Point of no return:** states from which under 5% of runs ever recovered. On held-out tasks, 9.7% of all agent steps were spent after the run had already lost. The median doomed run crossed that line at step 5 and kept going for 13 more.
- **Atlas:** a cross-task graph of patterns, measured within task so hard tasks can't fake the result. Verifying after the last edit: +15.1 pts resolve rate. Never editing source: -37.6 pts. A surprise: reproducing the bug first is slightly negative (-4.4 pts) in this data.
- **Early warning:** from the first 10 steps of a held-out run, the task graph tells same-task winners from losers with AUROC 0.64 vs 0.57 for the best baseline. At 3 to 5 steps no method does well, and we say so.
- **Kill doomed runs early:** stopping runs at a point of no return saves 9.7% of steps while losing 2.2% of wins.
- **For live agents:** the atlas is served read-only over MCP by `relate serve`. A Claude Code skill tells the agent to check itself before its first edit, after any error and before finishing. One Cypher query walks the agent's action history into a state, finds it in the atlas and returns a green, amber or red light plus what winning runs did next.

## How we built it (what connects to what)

- **Relate, single-file mode.** 620 per-task stores (`data/tasks/*.rl`) plus `data/atlas.rl`, all committed. No server, no account. `make demo` works offline from a fresh clone.
- **Per task:** `(:Run)-[:VISITS {step}]->(:State)`, `(:State)-[:NEXT {rate, ci}]->(:State)`, `(:State)-[:WRONG_TURN]->(:Task)`. Python only loads raw visits. Rates, Wilson CIs, advantage, `NEXT` edges, dead states and the wrong turn are all Cypher inside Relate.
- **Atlas:** `(:Pattern)-[:SEEN_IN {adv}]->(:Task)`, `(:Pattern)-[:LEADS_TO]->(:Pattern)`. Built from 496 train tasks; every metric is on 124 held-out tasks.
- **The loop:** each live agent run gets its own throwaway `.rl` and is merged into the atlas append-only (new `Run`, +1 counters; never overwritten). The atlas counter went from 22,827 to 22,850 during our bench.
- **Deterministic all the way.** A regex state grammar (`R`eproduced, `E`dited, `T`ested, `P`assing, last action, error) maps every step to a state. No model touches a label, a state or a verdict.
- Site: a static landing page and explorer (vanilla JS, SVG) whose data is exported from the `.rl` files.

## Challenges

- Getting runs to merge: a state grammar coarse enough that equivalent states from different runs meet, fine enough to separate winners from losers.
- The task-difficulty confound: pooled across tasks, the task's own base rate predicts outcomes with AUROC 0.75. Every effect and metric is computed within task.
- Honest evaluation: plain leave-one-out leaks a run's own label into its score, so we used 5-fold cross-fitting inside each task.

## Accomplishments

- A real, held-out failed run whose light goes red at step 4, while a winning run of the same task carries on.
- The whole thing runs from one folder of `.rl` files, offline, and plugs into an agent with one line.

## What we learned

Points of no return are task-specific (the cross-task atlas has almost none), but habits like verifying after an edit transfer across tasks. And our live bench was too easy: Claude Code solved 12/12 without the check and 10/11 with it, so it shows no lift either way. We report that as is.

## What's next

A harder live bench with more seeds; per-repo atlases; using the light as a stop signal in RL rollouts.

## Built with

Relate (embedded `.rl` stores, `relate serve --mcp`), Cypher, Python, scikit-learn (baselines only), Claude Code (live bench), vanilla JS + SVG.

## Links

- Repo: https://github.com/isthatananya/check-agent (topics: `relate`, `relate-neo4j-hackathon`)
- Run it: `git clone ... && pip install -r requirements.txt && make demo`
