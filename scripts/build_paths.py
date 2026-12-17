"""data/paths.parquet: one row per run of the 620 selected tasks, step sequences only.

Columns: run_id, task, split, model, resolved, steps (action tokens, "!" = error),
targets (repo-relative), error_sigs (hash or ""), chars (chars read + written per step).
No code and no raw text: just what the rulebook and the RL reward need, so
`rules eval` runs from a fresh clone.

Usage: python scripts/build_paths.py [--raw raw/data] [--workers 3]
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from checkagent.adapters.swe_agent import steps_from_messages  # noqa: E402

WORK = ROOT / "work"
OUT = ROOT / "data" / "paths.parquet"


def _shard(args):
    path, keep = args
    t = pq.read_table(path, columns=["instance_id", "model_name", "target", "trajectory"])
    shard = Path(path).stem.split("-")[1]
    ids, models, targets = (t.column(c).to_pylist() for c in ("instance_id", "model_name", "target"))
    trajs = t.column("trajectory")
    out = []
    for i in range(t.num_rows):
        rid = f"{ids[i]}#{shard}-{i}"
        if rid not in keep:
            continue
        msgs = trajs[i].as_py()
        steps = steps_from_messages(msgs)
        # chars per step, same proxy as checkagent.ingest (observation + AI text)
        mm = [m for m in msgs if m.get("role") in ("ai", "user")]
        chars = []
        for j, m in enumerate(mm):
            if m["role"] == "ai":
                obs = mm[j + 1].get("text") or "" if j + 1 < len(mm) and mm[j + 1]["role"] == "user" else ""
                chars.append(len(obs) + len(m.get("text") or ""))
        out.append({"run_id": rid, "task": ids[i], "model": models[i], "resolved": bool(targets[i]),
                    "steps": [s.token for s in steps], "targets": [s.target for s in steps],
                    "error_sigs": [s.error_sig or "" for s in steps], "chars": chars})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=str(ROOT / "raw" / "data"))
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    split = json.loads((WORK / "tasks.json").read_text())["split"]
    ref = {}
    with gzip.open(WORK / "runs.jsonl.gz", "rt", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            ref[r["id"]] = [s[0] + ("!" if s[1] else "") for s in r["steps"]]
    keep = set(ref)
    rows = []
    shards = sorted(str(p) for p in Path(a.raw).glob("*.parquet"))
    with ProcessPoolExecutor(a.workers) as ex:
        for chunk in ex.map(_shard, [(s, keep) for s in shards]):
            rows.extend(chunk)
            print(f"{len(rows)} runs", flush=True)
    bad = [r["run_id"] for r in rows if r["steps"] != ref[r["run_id"]]]
    assert not bad, f"{len(bad)} runs differ from work/runs.jsonl.gz, e.g. {bad[:3]}"
    assert len(rows) == len(ref), (len(rows), len(ref))
    for r in rows:
        r["split"] = split[r["task"]]
    rows.sort(key=lambda r: r["run_id"])
    cols = ["run_id", "task", "split", "model", "resolved", "steps", "targets", "error_sigs", "chars"]
    table = pa.table({c: [r[c] for r in rows] for c in cols})
    pq.write_table(table, OUT, compression="zstd", compression_level=19, use_dictionary=True)
    print(f"wrote {OUT} ({OUT.stat().st_size / 1e6:.1f} MB, {len(rows)} runs)")


if __name__ == "__main__":
    main()
