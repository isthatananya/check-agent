# Morning status (updated Fri Dec 11, ~23:30 IST)

## Preflight
- gh: logged in as isthatananya. Vercel: logged in, **not used** (your call: no deploy).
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
