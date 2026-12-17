"""Ingest nebius/SWE-agent-trajectories into a compact run table.

Reads the parquet shards, maps every trajectory through the grammar, and
writes `work/runs.jsonl.gz` (one line per run: id, task, model, resolved,
steps as [action, error, key, cost]) plus `work/tasks.json` (selection).

Usage: python -m checkagent.ingest [--raw raw/data] [--tasks 200]
"""
from __future__ import annotations

import argparse
import gzip
import json
import random
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pyarrow.parquet as pq

from .grammar import walk_messages

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "work"
SEED = 7


def _parse_shard(path: str) -> list[dict]:
    t = pq.read_table(path, columns=["instance_id", "model_name", "target", "trajectory", "exit_status"])
    out = []
    ids = t.column("instance_id").to_pylist()
    models = t.column("model_name").to_pylist()
    targets = t.column("target").to_pylist()
    exits = t.column("exit_status").to_pylist()
    trajs = t.column("trajectory")
    shard = Path(path).stem.split("-")[1]
    for i in range(t.num_rows):
        msgs = trajs[i].as_py()
        steps = walk_messages(msgs)
        out.append({
            "id": f"{ids[i]}#{shard}-{i}",
            "task": ids[i],
            "model": models[i],
            "resolved": bool(targets[i]),
            "exit": exits[i],
            # cost = characters the agent read + wrote at this step (token proxy: /4)
            "steps": [[s.action, int(s.error), s.key, s.obs_chars + s.ai_chars, s.command[:160]] for s in steps],
        })
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=str(ROOT / "raw" / "data"))
    ap.add_argument("--workers", type=int, default=10)
    args = ap.parse_args()

    shards = sorted(str(p) for p in Path(args.raw).glob("*.parquet"))
    WORK.mkdir(exist_ok=True)
    runs: list[dict] = []
    with ProcessPoolExecutor(args.workers) as ex:
        for chunk in ex.map(_parse_shard, shards):
            runs.extend(chunk)
            print(f"parsed {len(runs)} runs", flush=True)

    by_task: dict[str, list[dict]] = defaultdict(list)
    for r in runs:
        by_task[r["task"]].append(r)

    eligible = sorted(
        t for t, rs in by_task.items()
        if len(rs) >= 10
        and sum(r["resolved"] for r in rs) >= 3
        and sum(not r["resolved"] for r in rs) >= 3
    )
    rng = random.Random(SEED)
    shuffled = eligible[:]
    rng.shuffle(shuffled)
    n_test = round(len(shuffled) * 0.2)
    split = {t: ("test" if i < n_test else "train") for i, t in enumerate(shuffled)}

    stats = {
        "total_runs": len(runs),
        "total_tasks": len(by_task),
        "resolved_runs": sum(r["resolved"] for r in runs),
        "eligible_tasks": len(eligible),
        "eligible_runs": sum(len(by_task[t]) for t in eligible),
        "models": sorted({r["model"] for r in runs}),
    }
    (WORK / "tasks.json").write_text(json.dumps({"stats": stats, "split": split}, indent=1))
    with gzip.open(WORK / "runs.jsonl.gz", "wt", encoding="utf-8") as f:
        for t in eligible:
            for r in by_task[t]:
                f.write(json.dumps(r) + "\n")
    # Dataset-wide step counts (all runs) for headline denominators.
    with gzip.open(WORK / "all_runs_summary.jsonl.gz", "wt", encoding="utf-8") as f:
        for r in runs:
            f.write(json.dumps({"task": r["task"], "resolved": r["resolved"], "n": len(r["steps"]), "model": r["model"]}) + "\n")
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
