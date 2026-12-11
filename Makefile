PY ?= python
.PHONY: setup demo test check data graphs atlas eval site lift mcp

setup:            ## install Python deps (Relate CLI: curl -sSfL https://relatedb.ai/install.sh | bash)
	$(PY) -m pip install -r requirements.txt
demo:             ## fresh clone, no keys, no downloads: counts, metrics, a live check, the site
	$(PY) -m checkagent.demo
test:
	$(PY) -m pytest -q
check:            ## make check ACTIONS="search view edit run_tests!"
	$(PY) -m checkagent check --actions "$(ACTIONS)"
mcp:              ## serve the atlas to an MCP host over stdio, read-only
	relate serve --mcp stdio --database data/atlas.rl --read-only
data:             ## parse raw/data/*.parquet (download first, see README)
	$(PY) -m checkagent.ingest
graphs:           ## one Relate store per task: data/tasks/*.rl
	$(PY) -m checkagent.build_task_graphs
atlas:            ## data/atlas.rl from the train tasks
	$(PY) -m checkagent.build_atlas
eval:             ## results/metrics.json, early_stop.json, headlines.json
	$(PY) -m checkagent.evaluate
site:             ## site/data/*.json from the .rl stores
	$(PY) scripts/export_viewer.py
lift:             ## lift experiment with Claude Code (needs claude CLI); appends runs to the atlas
	$(PY) bench/run_lift.py --validate && $(PY) bench/run_lift.py --seeds 1 --jobs 2
