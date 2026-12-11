# Video script (about 110 s)

Record at 1280 px wide. Run `make demo` first; it serves the site at http://localhost:8765.

| Time | On screen | Say |
|---|---|---|
| 0:00 to 0:10 | Landing page hero. Click **Replay**. The light stays green, then goes red at step 4. | "Your agent didn't fail at step 40. It failed at step 4. It just didn't know yet." |
| 0:10 to 0:25 | Let the replay finish. Point at the caption, then the dashed line. | "Evals tell you if. Check Agent tells you where. This is a real failed run on a task we held out. At step 4 its edit was rejected, a state none of the task's other runs recovered from. It kept going for 16 more steps. On held-out tasks, nearly 10% of all agent steps came after the run had already lost." |
| 0:25 to 0:55 | Scroll to the subway map. Click the **wrong turn** station; show the side panel and the Cypher. Then a terminal: `relate query -d data/tasks/ByteInternet__pip-install-privates-20.rl --read-only < queries/01_wrong_turn.cypher` | "Every task is its own Relate graph. 46 runs merged into 40 states. Each station knows how many runs passed through and how many won. Here winners and losers split: winners' first edit went through and 81% of them won. The edit that got rejected: 0 of 7. All of it is Cypher inside Relate, one file per task." |
| 0:55 to 1:15 | Scroll to the results. Hover the three cards. | "From the first 10 steps, the task graph tells winners from losers of the same task with AUROC 0.64, against 0.57 for the best baseline. Earlier than that, nothing does well, and we say so. Stop runs at a point of no return: save about 10% of steps, lose 2% of wins." |
| 1:15 to 1:40 | Terminal: `python -m checkagent check --actions "search view edit!"` then `python -m checkagent.live count`. Then a Claude Code session with the checkagent MCP calling `read_cypher` (use a transcript in `bench/transcripts/*_with_*.jsonl` if not recording live). | "Agents can ask too. The atlas is one file, served read-only over MCP. Claude Code checks itself before its first edit and before it finishes. Every run it makes gets its own throwaway Relate store and is merged back into the atlas, append-only, so every run is remembered: watch the counter go up. On our small bench it changed nothing: both versions solved almost everything." |
| 1:40 to 1:50 | Landing page "One line to put it on your own agent". | "One .rl file. Runs offline. One line to plug into your own agent. Every failed run, warning the next one." |

Notes:
- Don't claim a lift: the bench was at ceiling (12/12 without, 10/11 with).
- If short on time, cut the 1:15 terminal bit and keep the MCP line as voice-over on the "One line" section.
