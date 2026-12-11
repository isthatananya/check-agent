# Morning status (updated Fri Dec 11, ~23:30 IST)

## Preflight
- gh: logged in as isthatananya. Vercel: logged in. Site deployed at https://check-agent-relate.vercel.app (Vercel project check-agent-relate; you asked for the deploy in the UX revamp).
- Relate CLI v1.6.0, relate-db 1.6.0, Python 3.12 venv, Claude Code 2.1.345.
- No `make` on this Windows machine: `make` targets are thin wrappers, run `python -m checkagent.demo` directly.

## Done
- 620 per-task Relate stores + atlas (`data/`), committed. 28,165 runs, 22,581 states, ~754k relationships.
- Early-warning eval on 124 held-out tasks, baselines, early-stop curve, headline numbers (`results/`).
- `python -m checkagent check` + `queries/09_check_me.cypher` (grammar walked inside Cypher), MCP docs, Claude Code skill (`skill/check-agent/`).
- Live loop: throwaway `.rl` per run, append-only merge into the atlas (22,827 to 22,850).
- Lift bench: 12 validated repos with hidden tests. 23/24 runs done (the machine ran low on memory). **12/12 without, 10/11 with: at ceiling, no lift.** Reported honestly.
- Site (`site/index.html`, `site/explore.html`), served by `make demo`.
- README, SUBMISSION.md, VIDEO_SCRIPT.md, DECISIONS.md.

## Headline numbers (all real, from results/)
- 9.7% of agent steps on held-out tasks came after the run had already lost.
- Median doomed run crossed its point of no return at step 5, then kept going 13 more steps.
- Early warning at 10 steps, within task: AUROC 0.64 [0.60, 0.68] vs 0.57 best baseline. Weak at 3 to 5 steps (said so).
- Kill doomed runs early: save 9.7% of steps, lose 2.2% of wins.
- Verifying after the last edit: +15.1 pts within task. Reproducing first: -4.4 pts (surprise).

## Your to-do
1. Run `python -m checkagent.demo`, look at http://localhost:8765 and `explore.html`.
2. Record the video from VIDEO_SCRIPT.md (about 110 s).
3. Paste SUBMISSION.md into Devpost; add the repo link and the video.
4. Submit before **Sat Dec 12, 7:30 am IST**.

## Optional, if you want
- Finish the last lift run: `python bench/run_lift.py --seeds 1 --jobs 1` (about 30 s, ~$0.01). It skips the 23 done runs.
- Earlier commits contain Claude Code "system" events in `bench/transcripts/` (plugin names, local temp paths; no name, email or keys). Current files are clean. Rewriting history is possible but not done.

## UX revamp (Dec 12, ~00:30 IST)
- Live: https://check-agent-relate.vercel.app. Repo homepage set to it.
- Hero is now a drop zone: Claude Code `.jsonl`, SWE-agent `.traj`, or pasted commands. Parsed client-side (`site/parse.js`), same rules as `checkagent/grammar.py` + `checkagent/live.py`; `tests/test_site_parser.py` runs the JS under node and checks it matches Python on all 23 bench transcripts and 40 dataset runs.
- Samples: a failed SWE-agent run (goes red at step 4), a winning run of the same task, and a Claude Code bench run. **No Claude Code bench run goes red** (Haiku solved almost everything), so that sample is labelled "ends amber".
- For a log from one of our tasks, the page uses that task's own graph with the run left out; otherwise the cross-task atlas.
- Lift card removed from the page; lift stays in the README.
- To record: drop one of your own sessions from `~/.claude/projects/<project>/`. Don't commit it.

## Redesign (Dec 12, ~01:15 IST)
- Site restyled as a printed monitor strip (light paper, ink trace, red point of no return). Hero is now the strip of the real held-out failed run; your own log prints a second strip plus the step rows. Explore page shares the new style. Same data, same parser (tests/test_site_parser.py passes). README image docs/hero.jpg updated.
