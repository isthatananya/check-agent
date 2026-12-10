# Decisions

One line each: what, why, alternative.

- Embedded Relate `.rl` files, no Neo4j server. Why: single-file stores ship in the repo and run offline. Alt: Aura instance (needs creds).
- Python 3.12 venv via uv. Why: system Python is 3.15, wheels lag. Alt: 3.15.
- Build brief (CLAUDE.md) kept local, gitignored. Why: internal planning notes, not for judges. Alt: commit it.
- Site built in `site/` but not deployed (owner's call). Alt: Vercel deploy.
- Lift experiment: 1 seed per repo per condition (owner's call, account usage). Alt: 3 seeds.
- LLM baseline: `claude -p` with Haiku, cached to disk (owner's call). Alt: OpenRouter.
