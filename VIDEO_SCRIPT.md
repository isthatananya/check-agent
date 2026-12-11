# Video script (about 110 s)

Record at 1280 px wide on the live site: https://check-agent-relate.vercel.app (or `make demo`, which serves it at http://localhost:8765). Before recording, copy one of your own Claude Code sessions from `~/.claude/projects/<project>/<session>.jsonl` to the desktop. Don't commit it.

| Time | On screen | Say |
|---|---|---|
| 0:00 to 0:15 | Landing page. Drag your own Claude Code `.jsonl` onto the drop zone. The verdict and the step-by-step timeline appear. | "Your agent didn't fail at step 40. It failed at step 4. It just didn't know yet. This is a real Claude Code session of mine. Drop it in, and every step gets a light, read entirely in the browser." |
| 0:15 to 0:35 | Click **SWE-agent run that failed**. Point at step 4 going red, the callout, then "One step earlier, the best move was". | "Evals tell you if. Check Agent tells you where. A real failed run on a task we held out. At step 4 its edit was rejected: none of the 10 other runs that got there ever won. One step earlier, runs whose edit went through won 81% of the time. It kept going for 16 more steps." |
| 0:35 to 1:00 | Scroll to **Why trust it**: the three numbers, then the map (white: this run, dashed: a winner). Then a terminal: `relate query -d data/tasks/ByteInternet__pip-install-privates-20.rl --read-only < queries/01_wrong_turn.cypher` | "The light is a count, not an opinion. 28,165 runs, one Relate graph per task, runs that reach the same state share a node. On held-out tasks, 9.7% of all agent steps came after the run had already lost. Stop runs there: save about 10% of steps, lose 2% of wins." |
| 1:00 to 1:25 | Scroll to **Put it in your agent**. Then a Claude Code session with the checkagent MCP calling `read_cypher` (or a transcript in `bench/transcripts/*_with_*.jsonl`). Then `python -m checkagent.live count`. | "Agents can ask too. The atlas is one file, served read-only over MCP: one line to add. Claude Code checks itself before its first edit and before it finishes. Each run gets a throwaway Relate store and is merged back append-only: watch the counter go up." |
| 1:25 to 1:45 | **Ask the atlas**: click a question, open **Show the Cypher**. | "Every answer is saved Cypher on one .rl file. Runs offline. Every failed run, warning the next one." |

Notes:
- Don't claim a lift: the bench was at ceiling (12/12 without, 10/11 with).
- Your own session might be all green. That's fine: say so, then go to the failed sample.
