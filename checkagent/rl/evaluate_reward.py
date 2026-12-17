"""Offline check of the process reward on held-out tasks: results/rl_reward.json.

Question: does the per-step shaping signal separate winning from losing runs
earlier than the outcome alone (which says nothing until the run ends)?

For every held-out run still going after k steps, score = sum of the shaping
terms so far = Phi(s_k) - Phi(s_0). AUROC for "this run will resolve", pooled
and within task (averaged over tasks with both outcomes), 95% CIs from a
cluster bootstrap over tasks. Two potentials, neither of which has seen the run:
  atlas     cross-task advantage, atlas built on the 496 train tasks only
  task_cf   the run's own task graph, 5-fold cross-fitted (runs are scored by a graph built
            without their fold, same protocol as checkagent/evaluate.py; plain leave-one-out
            is biased against each run's own outcome, so it is not used)
No RL training is run; this measures the signal, not training gains.

Usage: python -m checkagent.rl.evaluate_reward
"""
from __future__ import annotations

import json
import zlib
from collections import defaultdict
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from sklearn.metrics import roc_auc_score

from ..grammar import START, walk_actions
from .reward import K_SHRINK, Potential, shrink

ROOT = Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "results" / "rl_reward.json"
KS = (1, 3, 5, 10, 20)
BOOT, SEED, FOLDS = 2000, 7, 5


def _auc(y, s):
    y = np.asarray(y)
    return None if y.min() == y.max() else float(roc_auc_score(y, s))


def summarize(rows, rng):
    """rows: (task, fold, y, score). Within-task AUROC is averaged over (task, fold) groups,
    then over tasks: inside a group every run was scored by the same graph."""
    by, groups = defaultdict(list), defaultdict(list)
    for r in rows:
        by[r[0]].append(r)
        groups[(r[0], r[1])].append(r)
    tasks = sorted(by)
    per_group = {g: _auc([x[2] for x in rr], [x[3] for x in rr]) for g, rr in groups.items()}
    per_task = {}
    for t in tasks:
        vals = [a for (tt, _), a in per_group.items() if tt == t and a is not None]
        if vals:
            per_task[t] = float(np.mean(vals))
    y = np.array([r[2] for r in rows])
    s = np.array([r[3] for r in rows])
    idx = {t: np.array([i for i, r in enumerate(rows) if r[0] == t]) for t in tasks}
    pooled, within = [], []
    wt = sorted(per_task)
    for _ in range(BOOT):
        ii = np.concatenate([idx[tasks[b]] for b in rng.choice(len(tasks), len(tasks))])
        a = _auc(y[ii], s[ii])
        if a is not None:
            pooled.append(a)
        within.append(float(np.mean([per_task[wt[b]] for b in rng.choice(len(wt), len(wt))])))
    ci = lambda xs: [round(float(np.percentile(xs, 2.5)), 4), round(float(np.percentile(xs, 97.5)), 4)]  # noqa: E731
    return {"runs": len(rows), "tasks": len(tasks), "auroc_pooled": round(_auc(y, s), 4), "auroc_pooled_ci95": ci(pooled),
            "auroc_within_task": round(float(np.mean(list(per_task.values()))), 4), "auroc_within_task_ci95": ci(within),
            "tasks_within": len(per_task)}


def main() -> None:
    t = pq.read_table(ROOT / "data" / "paths.parquet", columns=["run_id", "task", "split", "resolved", "steps"])
    runs = [r for r in t.to_pylist() if r["split"] == "test"]
    phi = Potential()
    for r in runs:
        r["keys"] = [START] + walk_actions(r["steps"])
    # 5-fold cross-fitted task potentials (a run counts once per state it visits)
    stats = defaultdict(lambda: {"N": 0, "K": 0, "s": defaultdict(lambda: [0, 0]),
                                 "f": defaultdict(lambda: {"N": 0, "K": 0, "s": defaultdict(lambda: [0, 0])})})
    for r in runs:
        r["fold"] = zlib.crc32(r["run_id"].encode()) % FOLDS
        d = stats[r["task"]]
        f = d["f"][r["fold"]]
        for x in (d, f):
            x["N"] += 1
            x["K"] += r["resolved"]
            for k in set(r["keys"]):
                x["s"][k][0] += 1
                x["s"][k][1] += r["resolved"]

    def cf(r, key):
        d, f = stats[r["task"]], stats[r["task"]]["f"][r["fold"]]
        n, k = d["s"][key][0] - f["s"][key][0], d["s"][key][1] - f["s"][key][1]
        N, K = d["N"] - f["N"], d["K"] - f["K"]
        if n <= 0 or N <= 0:
            return 0.0
        return shrink(k / n - K / N, n)

    rng = np.random.default_rng(SEED)
    out = {"potential": f"adv * n / (n + {K_SHRINK})", "gamma": 1.0, "split": "124 held-out tasks", "k": {}}
    for k in KS:
        rows_a, rows_t = [], []
        for r in runs:
            if len(r["steps"]) <= k:
                continue
            ka = r["keys"][k]
            rows_a.append((r["task"], 0, int(r["resolved"]), phi.atlas.get(ka, 0.0) - phi.atlas.get(START, 0.0)))
            rows_t.append((r["task"], r["fold"], int(r["resolved"]), cf(r, ka) - cf(r, START)))
        out["k"][str(k)] = {"atlas": summarize(rows_a, rng), "task_cf": summarize(rows_t, rng),
                            "outcome_alone": "AUROC 0.5: the outcome reward is 0 at every step before the end"}
        a, b = out["k"][str(k)]["atlas"], out["k"][str(k)]["task_cf"]
        print(f"k={k:<3} atlas within {a['auroc_within_task']} {a['auroc_within_task_ci95']} pooled {a['auroc_pooled']}  "
              f"task_cf within {b['auroc_within_task']} {b['auroc_within_task_ci95']} pooled {b['auroc_pooled']}  n={a['runs']}")
    out["note"] = ("Sum of shaping terms through step k equals Phi(s_k) - Phi(s_0), so this is the early-warning signal "
                   "delivered as a dense reward. It measures signal only: no RL training was run, so no claim about "
                   "training gains.")
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
