"""The loop: every live run gets its own throwaway Relate store, then is merged
into the atlas append-only.

1. `tokens_from_stream` maps a Claude Code `--output-format stream-json`
   transcript onto the same action grammar the atlas was built with.
2. `record_run` writes the run into a fresh throwaway `.rl` (Run, States,
   VISITS): one tiny graph per job, the way Relate is meant to be used.
3. `merge_into_atlas` reads that store through Relate and appends it to
   `data/atlas.rl`: a new (:Run {source: 'live'}) and +1 counters on every
   Pattern it visited (live_n, live_resolved). Nothing existing is
   overwritten; merging the same run twice is a no-op.

Usage:
  python -m checkagent.live merge runs_tmp/<run>.rl      # merge one throwaway store
  python -m checkagent.live count                       # atlas run counter
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import relate

from .adapters.claude_code import bash_action, parse_events  # noqa: F401  (bash_action re-exported)
from .grammar import START, describe_key, walk_actions

ROOT = Path(__file__).resolve().parent.parent
ATLAS = ROOT / "data" / "atlas.rl"

def tokens_from_stream(lines, initial_files: set[str]) -> tuple[list[str], dict]:
    """Claude Code stream-json lines -> action tokens ("!" = errored) + stats.

    Thin wrapper over the Claude Code adapter (checkagent/adapters/claude_code.py).
    """
    steps, stats = parse_events(lines, initial_files, end_with_submit=False)
    return [s.token for s in steps], stats


RUN_SCHEMA = [
    "CREATE CONSTRAINT state_key IF NOT EXISTS FOR (s:State) REQUIRE s.key IS UNIQUE",
    "CREATE CONSTRAINT run_id IF NOT EXISTS FOR (r:Run) REQUIRE r.id IS UNIQUE",
]

RECORD = """
MERGE (r:Run {id: $id})
SET r.resolved = $resolved, r.model = $model, r.task = $task, r.condition = $condition,
    r.n_steps = size($keys), r.tokens = $tokens
WITH r
UNWIND range(0, size($keys) - 1) AS i
MERGE (s:State {key: $keys[i]})
SET s.label = $labels[i]
MERGE (r)-[:VISITS {step: i + 1}]->(s)
"""


def record_run(path: Path, run_id: str, tokens: list[str], resolved: bool, *, model: str = "",
               task: str = "", condition: str = "") -> Path:
    """Write one run into its own throwaway .rl store."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    keys = [START] + walk_actions(tokens)
    with relate.connect(str(path)) as c:
        for s in RUN_SCHEMA:
            c.execute(s)
        c.execute(RECORD, {"id": run_id, "resolved": resolved, "model": model, "task": task,
                           "condition": condition, "keys": keys, "labels": [describe_key(k) for k in keys],
                           "tokens": " ".join(tokens)})
    return path


READ_RUN = """
MATCH (r:Run)-[v:VISITS]->(s:State)
WITH r, v.step AS step, s.key AS key ORDER BY step
RETURN r.id AS id, r.resolved AS resolved, r.model AS model, r.task AS task,
       r.condition AS condition, r.tokens AS tokens, collect(key) AS path
"""

# Append-only: a run already in the atlas is never merged twice; counters only grow.
MERGE_LIVE = """
OPTIONAL MATCH (old:Run {id: $id})
WITH old WHERE old IS NULL
CREATE (r:Run {id: $id, source: 'live', resolved: $resolved, model: $model, task: $task,
               condition: $condition, path: $path_str, n_steps: size($path) - 1, tokens: $tokens})
WITH r
UNWIND $path AS key
WITH r, collect(DISTINCT key) AS keys
UNWIND keys AS key
MATCH (p:Pattern {key: key})
SET p.live_n = coalesce(p.live_n, 0) + 1,
    p.live_resolved = coalesce(p.live_resolved, 0) + CASE WHEN $resolved THEN 1 ELSE 0 END
WITH r, count(p) AS touched
MATCH (a:Atlas {id: 'atlas'})
SET a.n_live_runs = coalesce(a.n_live_runs, 0) + 1
SET a.n_runs = a.n_source_runs + a.n_live_runs
RETURN touched, a.n_runs AS atlas_runs, a.n_live_runs AS live_runs
"""


def merge_into_atlas(run_store: Path, atlas: Path = ATLAS) -> dict:
    with relate.connect(str(run_store), read_only=True) as c:
        run = c.execute(READ_RUN).single().data()
    with relate.connect(str(atlas)) as c:
        row = c.execute(MERGE_LIVE, {**run, "path_str": " > ".join(run["path"])}).fetchall()
        n = c.execute("MATCH (a:Atlas) RETURN a.n_runs AS runs, a.n_live_runs AS live").single().data()
    return {"run": run["id"], "merged": bool(row), "atlas_runs": n["runs"], "live_runs": n["live"]}


def atlas_count(atlas: Path = ATLAS) -> dict:
    with relate.connect(str(atlas), read_only=True) as c:
        return c.execute("MATCH (a:Atlas) RETURN a.n_runs AS runs, a.n_source_runs AS source, "
                         "a.n_live_runs AS live").single().data()


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "merge":
        print(json.dumps(merge_into_atlas(Path(sys.argv[2]))))
    elif len(sys.argv) >= 2 and sys.argv[1] == "count":
        print(json.dumps(atlas_count()))
    else:
        print(__doc__)
