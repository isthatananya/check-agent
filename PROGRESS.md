# Progress: Check Agent v1

Status against NEXT.md (v1.1) and the follow-up order of 2026-12-17. Every number comes from a file in `results/` or `rules/RESULTS.md`. The site and repository are public from a single root commit. The original full history is in a verified bundle outside the repository. Launch media passed the 50% visual check, and the site serves the new OG asset. No announcement has been posted.

| # | item | status | where |
|---|---|---|---|
| 1 | Token cost | done. Target met by the hook (1.3%), not by the MCP route (57.3%). Hook is now the default install; MCP is `--mcp` | `results/token_overhead.json`, `checkagent/hook.py`, `checkagent/install.py` |
| 2 | SWE-bench Verified lift | pilot and freeze completed; the background runner exited after 16 main runs, before grading or summary. No lift result yet | `bench/swebench/`, `results/lift_swebench.json` when done |
| 3 | RL env, verifiers env, TRL example, Modal GRPO smoke, docs | done. Smoke ran on Modal: 3 iterations, 217.6 GPU s, about $0.05. verifiers and TRL files are marked untested | `checkagent/rl/`, `results/rl_smoke.json`, `docs/rl.md` |
| 4 | CA005 matched control | done; stays unproven (decision-matched held-out -3.4 [-9.8, +3.3]) | `rules/RESULTS.md` |
| 5 | Show-the-Cypher toggles | done; the shown leave-one-out query reproduces all 21 replay steps | `site/index.html`, `scripts/export_viewer.py` |
| 6 | One-decimal percentages | done (site, `rules/RESULTS.md`) | |
| 7 | Source links: x.com/mandelbrotted "follow for launch", repo URL in one constant | done | `site/config.js` |
| 8 | Real atlas data in the sphere | done: 152 states, 320 moves, 3 dead | `site/data/sphere.json` |
| 9 | Launch flag | done, see below | `site/config.js` |
| 10 | README and site reframed around what's proven | done | `README.md`, `site/index.html` |
| 11 | LICENSE, CI, Vercel cleanup | LICENSE done. CI and the Vercel deletion wait on Ananya | see open decisions |
| 12 | LAUNCH.md drafts | done: main quote post plus 2 alternatives, drafts only | `LAUNCH.md` |
| | Copy cleanup (2026-12-17 order) | done, see below | |
| | MEDIA.md | done: assets, shot list, 60 s script, do-not-say list, alt text | `MEDIA.md` |

## Item 1: token overhead, final

Bench v2, Claude Haiku via Claude Code headless, 15 tasks x 3 seeds, runs sequential, same prompt and max turns in every arm. Overhead = mean input tokens (input + cache read + cache creation) with / without, minus 1; 95% CI is a cluster bootstrap over tasks.

| setup | input tokens | turns with / without | cost overhead | resolved with / without |
|---|---|---|---|---|
| before: MCP, full JSON answers, old skill | +60.9% [49.7, 74.0] | 9.0 / 6.2 | +39.1% | 45 / 45 |
| MCP, 3-line answers (first try, still JSON-wrapped) | +61.0% [53.4, 69.5] | 8.8 / 6.0 | +28.4% | 44 / 45 |
| MCP, 3-line plain text, trimmed skill | +57.3% [41.2, 74.7] | 8.6 / 5.9 | +25.7% | 44 / 42 |
| hook (new default) | +1.3% [-6.8, 10.7] | 6.5 / 5.9 | +0.5% | 45 / 42 |

Why the MCP route can't reach 15%: the answer text is a small share of the cost. The extra turns are the cost. Every check is a tool call, every turn re-sends the whole context, and the check also prompts the agent to re-verify. Shorter answers moved it 3.6 points. The hook adds no tool calls because it rides on tool results the agent already gets, and it is silent while the light is green: 236 tool calls across 45 runs, 29 of them not green, in 11 runs.

Resolve rates are not a lift claim: the bench is near ceiling and 45 vs 42 is 3 runs.

## Item 2: SWE-bench cost estimate (written before the run)

The pilot completed and the task list was frozen before any with-arm run. The `--all` process exited after 16 main runs, before grading or summary. Its stderr log is empty and the stdout log has no stop reason. No main comparison or lift result exists yet. The runner has not been restarted.

Measured inputs:
- Agent runs (Claude Code, Haiku, max 60 turns, local checkout): 3 pilot runs cost $0.025, $0.007 and $0.009 (mean $0.014) and took 427 s, 21 s and 26 s (`results/swebench_pilot_runs.jsonl`).
- Grading on Modal (official harness, prebuilt eval images, 4-CPU sandboxes): $0.064 for one instance and $0.119 for two, from Modal's billing report. About $0.06 per graded patch.

| part | count | low | expected | high |
|---|---|---|---|---|
| gold check (reference patch per pilot task) | 60 grades | $3.0 | $3.6 | $5.4 |
| pilot agent runs (60 tasks x 2 seeds, without) | 120 runs | $1.7 | $3.6 | $7.2 |
| pilot grading | 120 grades | $6.0 | $7.2 | $10.8 |
| main agent runs (about 30 tasks x 3 seeds x 2 arms) | 180 runs | $2.5 | $5.4 | $10.8 |
| main grading | 180 grades | $9.0 | $10.8 | $16.2 |
| **total** | | **$22** | **$31** | **$50** |

Low uses the measured agent mean and $0.05 a grade; expected uses $0.03 a run (the pool is mostly sphinx and xarray, bigger than the measured requests tasks) and $0.06 a grade; high doubles agent cost and adds 50% to grading. The expected total is under $40, so it runs. The runner checks agent plus Modal spend (Modal's own billing report) before every 10 agent runs and every 20 grades and stops $2 short of $40. In the high case the cap would cut main grading short; the summary then reports what it has.

Wall time: about 3 minutes an agent run on average, so roughly 15 hours of agent runs plus a few hours of grading.

Setup changes made for this run (logged in DECISIONS):
- swebench 5.0.2's Modal path doesn't work as shipped: it builds images from scripts `TestSpec` no longer has, writes sandbox files with an API Modal 1.x removed, writes a cgroup file Modal now refuses, and returns a path Windows can't unpickle. `bench/swebench/grade_modal.py` patches those four spots in the local harness copy (`work/swe-venv`, not in the repo); grading logic is unchanged. A gold patch graded through it: pytest-dev__pytest-10051 resolved.
- psf__requests-2317's gold patch fails one test that calls an external HTTP service. So before freezing, each pilot task's reference patch is graded, and tasks whose own fix fails are dropped (`results/swebench_gold.json`).
- "with" is now the default install (the hook), not the MCP server.

## Item 9: the launch flag

`site/config.js` holds `LAUNCHED: false`, `REPO_URL` (the only place the repo URL appears in site code) and the pre-launch link (https://x.com/mandelbrotted, "follow for launch").

- `LAUNCHED: false`: every `a[data-source]` points to x.com, anything marked `data-launch` is removed, `<template data-launch>` blocks stay inert.
- `LAUNCHED: true`: links point to the repo with their own text, and each `<template data-launch>` is replaced by its content.
- The launch-only copy (rulebook and RL evidence, a 4th install column "in your rl trainer") lives on branch `launch-copy` only. Checked locally both ways: off renders nothing launch-only; on renders both blocks, 4 install columns and repo links.

To launch: merge `launch-copy`, set `LAUNCHED: true`, push. Then make the repo public.

## Copy cleanup

- Removed old event-specific files and wording from current product copy. Storage is named once, low in the README, as Neo4j's embedded graph DB.
- The GitHub topics are coding-agents and neo4j. The repo is private.
- The local, gitignored planning brief was deleted. `.impeccable/` remains untracked with old design notes.
- Existing Git history was not rewritten.

## Renaming the Vercel project (for you)

The project is `check-agent-relate`, so the default URL is check-agent-relate.vercel.app.

1. Vercel dashboard, project `check-agent-relate`, Settings, General, Project Name: change it (e.g. `check-agent`). The new `<name>.vercel.app` domain is assigned if it is free.
2. Settings, Domains: check that the new domain is listed, and whether the old `check-agent-relate.vercel.app` still is. Remove the old one if you don't want it to resolve. Add a custom domain here if you have one.
3. Locally: run `vercel link` in `site/` again (the link lives in `site/.vercel/project.json`). The project ID doesn't change, so Git deploys keep working.
4. Repo homepage: `gh repo edit isthatananya/check-agent --homepage https://<new>.vercel.app`.
5. Search the repo for `check-agent-relate` and update what's left (PRODUCT.md, DECISIONS.md).

## What reaches main

The remote main still serves the pre-launch site. Local main merges `launch-copy`, enables the launch flag, uses the real repo URL for source links, and includes the launch results in `site/data/summary.json`. Nothing from this local launch prep has been pushed.

The rewritten history removes local user paths and the old event name from commit messages. Local history checks found zero matches. The test failure on original main and rewritten main came from Windows Python being sent to WSL Bash; LocalSandbox now selects Git Bash on Windows. The full suite passes: 55 tests. `python -m checkagent.demo --no-serve` passes; `make` is not installed here.

The full graph export ran out of memory while the SWE-bench runner was active. The launch-only exporter mode updates `summary.json` from existing graph exports and `results/lift.json` without rebuilding the graphs. It completed. The SWE-bench runner's untracked results were left alone. The later runner exit has no recorded cause.

## Secrets check

Checked the tracked paths on `v1.1` and `launch-copy` for environment, auth token, key and credential file names. None were found. Git history had no matches for the embedded database URL prefix, the authorization header prefix or the Anthropic environment variable prefix. Other matches were ordinary words and code identifiers. No credential was found and no history was changed.

## Summary for Ananya

**Headline numbers** (unchanged, held-out, 95% CIs): 28,165 runs, 620 tasks; 9.7% of steps after the point of no return; first red at median step 5, then 13 more steps; AUROC 0.64 vs 0.57 at k=10; the early-stop table; +15.1 and -4.4 habits. Rulebook: CA003 -21.9 and CA001 -13.3 pass the gate; CA005 now has a matched control and stays unproven.

**What changed**
- The hook is the default install and costs 1.3% input tokens; the MCP route costs 57.3% and is opt-in.
- 3-line answers, `detail=True` for the full payload, trimmed tool descriptions and skill.
- RL environment (`reset`/`step`, wrong-turn start with an exact replay check), smoke-tested with GRPO on Modal. It runs end to end; 0 of 36 episodes passed, so it says nothing about learning. The smoke run found a crash on unbalanced quotes, now fixed with a test.
- Site: Cypher behind each number, real sphere, one-decimal formatting, launch flag.
- Old event-specific copy removed; storage credited once as Neo4j's embedded graph DB.
- Tests: 55 pass.

**Spend** (this round): token benches 225 Claude Haiku runs, $1.44; Modal GRPO smoke $0.07 by Modal's billing (both attempts). The SWE-bench runner exited before grading; there is no lift claim. See item 2.

**Launch status and follow-ups**
- The production alias serves the launched site, and the public source link and README were checked signed out.
- The two named older Vercel deployments were removed. The current production deployment remains ready.
- CI remains in `.github/ci-drafts/rules.yml`. The current GitHub token lacks `workflow` scope, so the draft was not pushed as a workflow.
- The project environment passed 55 tests after publication.
- `docs/hero.jpg`, `docs/og.png` and two result cards are present. The cards and OG image were checked at 50% scale.
- Record about 20 seconds of the hook firing on a real task for post 3. The thread in LAUNCH.md remains unposted by request.
- An optional Vercel project rename is documented above.

## UI revamp production release

The reviewed landing-page redesign was approved for production on 2026-12-18 and promoted to `main`. It puts a held-out wrong-turn case beside the opening copy, moves real samples ahead of upload, makes the longer graph story optional on small screens, and separates a checker warning from the recorded outcome. The project environment passed 55 tests, the inline browser script passed Node's syntax check, and the three sample flows were checked in the local preview.

The follow-up preview brings the real graph atlas directly after the opening evidence, with a rotating 3D projection driven by the existing state and move export. Visitors can drag to orbit it, and scrolling changes its view. A saved light/dark toggle, subtle diagnostic-card tilt, background dots, and section reveals complete the new motion system; reduced-motion settings keep a static view. The graph remains visible on phones, while the long terminal example stays on larger screens. Desktop, tablet and phone layouts, both themes, orbit drag and a failed-run sample were checked in the local browser. The full project suite passed 55 tests; inline JavaScript syntax and `git diff --check` passed. The SWE-bench runner files remain untouched.

The hero now includes a visible button linking to the public GitHub repository, including on phones. This makes the source easier to find from the landing page.
