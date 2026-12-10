"""Build one Relate single-file store per task: data/tasks/<instance_id>.rl

Python loads raw facts; Cypher (checkagent/cypher.py) derives the rest.
Rebuilding is idempotent: the store is recreated from the run table.

Usage: python -m checkagent.build_task_graphs [--limit N] [--workers 8]
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import relate

from . import cypher as Q
from .grammar import START, describe_key, parse_key

ROOT = Path(__file__).resolve().parent.parent
TASKS_DIR = ROOT / "data" / "tasks"


def load_runs(path: Path | None = None) -> dict[str, list[dict]]:
    path = path or ROOT / "work" / "runs.jsonl.gz"
    by: dict[str, list[dict]] = defaultdict(list)
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            by[r["task"]].append(r)
    return by


WORK_TASKS_DIR = ROOT / "work" / "tasks"
MANIFEST = ROOT / "data" / "manifest.json"
N_COMMITTED_TRAIN = 76


def manifest() -> dict:
    """Split + which task stores are committed (all test tasks, a seeded train sample)."""
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text())
    import random
    split = json.loads((ROOT / "work" / "tasks.json").read_text())["split"]
    train = sorted(t for t, s in split.items() if s == "train")
    keep = set(random.Random(11).sample(train, N_COMMITTED_TRAIN)) | {t for t, s in split.items() if s == "test"}
    m = {"split": split, "committed": sorted(keep)}
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(m, indent=1))
    return m


def task_path(task: str) -> Path:
    """Committed stores live in data/tasks; the rest in work/tasks (rebuildable)."""
    p = TASKS_DIR / f"{task}.rl"
    if p.exists():
        return p
    m = manifest()
    return p if task in set(m["committed"]) else WORK_TASKS_DIR / f"{task}.rl"


def write_task_graph(conn, task: str, runs: list[dict], keep_cmds: bool = False) -> None:
    """Load raw facts, then let Cypher derive every statistic.

    keep_cmds stores each run's command list (for replays); it is on only for
    held-out (test split) tasks to keep committed stores small.
    """
    for s in Q.SCHEMA:
        conn.execute(s)
    conn.autocommit = False
    conn.execute(Q.LOAD_TASK, {"id": task})
    conn.execute(Q.LOAD_RUNS, {"runs": [
        {"id": r["id"], "model": r["model"], "resolved": r["resolved"], "n_steps": len(r["steps"]), "exit": r["exit"],
         # cost: characters read + written over the run (token proxy: chars / 4)
         "cost": sum(s[3] for s in r["steps"]),
         "cmds": [s[4][:120] for s in r["steps"]] if keep_cmds else None}
        for r in runs]})
    keys = sorted({START} | {s[2] for r in runs for s in r["steps"]})
    conn.execute(Q.LOAD_STATES, {"keys": [{"key": k, "label": describe_key(k), **parse_key(k)} for k in keys]})
    visits = []
    for r in runs:
        visits.append({"run": r["id"], "key": START, "step": 0})
        for i, st in enumerate(r["steps"], start=1):
            visits.append({"run": r["id"], "key": st[2], "step": i})
    for i in range(0, len(visits), 5000):
        conn.execute(Q.LOAD_VISITS, {"visits": visits[i:i + 5000]})
    conn.commit()
    conn.autocommit = True
    for stmt in Q.DERIVE:
        conn.execute(stmt)


def build_one(args: tuple[str, list[dict], bool]) -> dict:
    task, runs, keep_cmds = args
    p = task_path(task)
    if p.exists():
        p.unlink()
    with relate.connect(str(p)) as conn:
        write_task_graph(conn, task, runs, keep_cmds)
        t = conn.execute("MATCH (t:Task) RETURN t.n_runs AS n, t.base_rate AS b").single()
        ns = conn.execute("MATCH (s:State) RETURN count(s) AS c").single()["c"]
        ne = conn.execute("MATCH ()-[e:NEXT]->() RETURN count(e) AS c").single()["c"]
        wt = conn.execute("MATCH (s:State)-[w:WRONG_TURN]->() RETURN s.key AS key, w.gap AS gap").fetchall()
        dead = conn.execute("MATCH (s:State {dead: true}) RETURN count(s) AS c").single()["c"]
    return {"task": task, "n_runs": t["n"], "base_rate": t["b"], "states": ns, "next": ne,
            "wrong_turn": wt[0]["key"] if wt else None, "gap": wt[0]["gap"] if wt else None,
            "dead": dead, "bytes": os.path.getsize(p)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    TASKS_DIR.mkdir(parents=True, exist_ok=True)
    WORK_TASKS_DIR.mkdir(parents=True, exist_ok=True)
    by = load_runs()
    split = manifest()["split"]
    tasks = sorted(by)
    if args.limit:
        tasks = tasks[: args.limit]
    out = []
    with ProcessPoolExecutor(args.workers) as ex:
        for i, res in enumerate(ex.map(build_one, [(t, by[t], split.get(t) == "test") for t in tasks]), 1):
            out.append(res)
            if i % 50 == 0 or i == len(tasks):
                print(f"{i}/{len(tasks)} graphs", flush=True)
    (ROOT / "work").mkdir(exist_ok=True)
    (ROOT / "work" / "task_build.json").write_text(json.dumps(out, indent=1))
    n_wt = sum(1 for o in out if o["wrong_turn"])
    print(f"tasks {len(out)}  with wrong turn {n_wt}  states {sum(o['states'] for o in out)}  "
          f"NEXT {sum(o['next'] for o in out)}  dead states {sum(o['dead'] for o in out)}  "
          f"MB {sum(o['bytes'] for o in out) / 1e6:.1f}")


if __name__ == "__main__":
    main()
