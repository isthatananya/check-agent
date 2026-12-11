# Decisions

One line each: what, why, alternative.

- Embedded Relate `.rl` files, no Neo4j server. Why: single-file stores ship in the repo and run offline. Alt: Aura instance (needs creds).
- Python 3.12 venv via uv. Why: system Python is 3.15, wheels lag. Alt: 3.15.
- Build brief (CLAUDE.md) kept local, gitignored. Why: internal planning notes, not for judges. Alt: commit it.
- Site built in `site/` but not deployed (owner's call). Alt: Vercel deploy.
- Lift experiment: 1 seed per repo per condition (owner's call, account usage). Alt: 3 seeds.
- LLM baseline: `claude -p` with Haiku, cached to disk (owner's call). Alt: OpenRouter.
- Live check is one Cypher statement (queries/09_check_me.cypher) that walks the grammar inside Relate with reduce. Why: the same query serves the CLI and any MCP agent with only the stock `read_cypher` tool. Alt: a custom Python MCP server.
- Rare states fall back to a milestone-level estimate (same R, E, P, X; any T and action). Why: SWE-agent rarely ran test runners, Claude Code does constantly. Alt: return unknown.
- Lift bench graded by hidden tests copied in after the run, visible tests restored. Why: SWE-bench style; agents cannot pass by editing tests. Alt: visible failing test.
- Lift agent model: Haiku, 30 max turns, --strict-mcp-config in both arms. Why: cheapest, most room to fail. Result: ceiling anyway (12/12 vs 10/11); reported as no measurable lift, tasks not tuned after seeing results.
- Lift run stopped at 23/24 when the machine ran low on memory; not restarted (owner's call pending).
- Transcripts committed without "system" events (local environment metadata). Alt: no transcripts.
- Viewer and landing page share one renderer in site/ (index.html + explore.html) instead of a separate viewer/ folder. Why: one subway-map implementation. Alt: duplicate code in viewer/index.html.
- Hero replay uses the within-task leave-one-run-out light, not the atlas. Why: the atlas is a cross-task prior and too blunt for one task. For a failed run, leaving it out can only raise the rates it sees, so the light errs toward green. The run is chosen by a fixed rule in scripts/export_viewer.py and labelled an illustration.
- Site not deployed (owner's call); `make demo` serves it locally.
- Deployed site/ to Vercel (project check-agent-relate). Why: user reversed the no-deploy call in the UX revamp. Alt: GitHub Pages.
- Browser parser mirrors Python exactly (Bash `cat` -> view, `grep` -> search, python script -> run_repro), checked by a node-vs-Python test. Why: one grammar, two runtimes, no drift. Alt: a looser JS-only mapping.
- Claude Code sample labelled "ends amber", not red. Why: none of the 23 bench transcripts goes red; we don't fake one. Alt: commit a private session (rejected: privacy).
- Logs from a known task are lit from that task's graph with the run left out (same leave-one-run-out rule as the replay). Why: sharper and matches the hero story. Alt: atlas only.
- Simplified map: forward edges with n >= 3, orthogonal routing, islands dropped. Why: readable at a glance. Full map stays on explore.html.
- Vercel project root directory set to site/ (framework none). Why: linking connected the GitHub repo and a push built the repo root, which 404d. Alt: unlink git and deploy by CLI only.
- Site redesigned as "The Monitor Strip" (owner asked for a full anti-slop redesign, Dec 12 ~01:00 IST): paper strip with a millimetre grid under the charts, the run's odds per step drawn as an ink trace with 95% intervals and a ghost winning run, report layout with side heads. Removed the dark glow look, stat-card trio and repeated card pairs. Why: the old page read as a generic dark dev-tool template. Alt: refine the dark instrument cluster.
