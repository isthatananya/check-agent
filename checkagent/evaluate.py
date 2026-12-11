"""Early-warning metric, baselines, early stopping and headline numbers.

Everything is evaluated on the 124 held-out test tasks (seeded 80/20 split),
reading the committed Relate stores:

* within task  -- 5-fold cross-fitting inside each task: a run is scored by its
                  task graph rebuilt WITHOUT its fold (the other 80% of runs).
                  Its first k steps are walked and the reached state's success
                  rate is the score. Within-task AUROC is computed per
                  (task, fold), where every scored run sees the same graph.
                  (Plain leave-one-run-out is biased here: subtracting a run's
                  own label makes the score anti-correlated with it.)
* cross task   -- the atlas (built from train tasks only) scores the state.
* baselines    -- task base rate, model identity, heuristics (LR on 3 features),
                  LR on the bag of action types; all learned ones are fit on the
                  atlas's train runs. Optional cached LLM baseline.

Only runs still going after k steps are scored (a run that already ended is
not an early warning). AUROC for predicting resolve; 95% CIs from a cluster
bootstrap over tasks.

Usage: python -m checkagent.evaluate            (full, writes results/)
       python -m checkagent.evaluate --quick    (k=5 graph score only, prints)
"""
from __future__ import annotations

import argparse
import json
import statistics
import zlib
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import relate
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from .build_task_graphs import manifest, task_path
from .grammar import ACTIONS, START, parse_key

ROOT = Path(__file__).resolve().parent.parent
ATLAS = ROOT / "data" / "atlas.rl"
RESULTS = ROOT / "results"
KS = (3, 5, 10)
SMOOTH = 2.0          # pseudo-runs pulling a state's rate toward the task base rate
DEAD_SUPPORT = 10     # a point of no return needs >= 10 runs
N_BOOT = 1000
N_FOLDS = 5
SEED = 0

# ----------------------------------------------------------------- loading

Q_TASK = "MATCH (t:Task) RETURN t.id AS id, t.n_runs AS n, t.n_resolved AS k"
Q_STATES = "MATCH (s:State) RETURN s.key AS key, s.n_runs AS n, s.n_resolved AS k"
Q_RUNS = ("MATCH (r:Run)-[v:VISITS]->(s:State) "
          "WITH r, collect({i: v.step, k: s.key}) AS seq "
          "RETURN r.id AS id, r.resolved AS y, r.model AS model, r.costs AS costs, r.cmds AS cmds, seq")
Q_WRONG = ("MATCH (s:State)-[w:WRONG_TURN]->(:Task) "
           "RETURN s.key AS key, w.bad_next AS bad, w.good_next AS good, w.gap AS gap, "
           "w.good_rate AS good_rate, w.bad_rate AS bad_rate, w.good_action AS good_action, w.bad_action AS bad_action")


def load_task(task: str) -> dict:
    with relate.connect(str(task_path(task)), read_only=True) as c:
        t = c.execute(Q_TASK).single().data()
        states = {r["key"]: (r["n"], r["k"]) for r in c.execute(Q_STATES).fetchall()}
        runs = []
        for r in c.execute(Q_RUNS).fetchall():
            d = r.data()
            d["path"] = [x["k"] for x in sorted(d.pop("seq"), key=lambda x: x["i"])]
            runs.append(d)
        wt = c.execute(Q_WRONG).fetchall()
    # Fold counts: per fold, distinct runs (and wins) that visited each state.
    folds = [defaultdict(lambda: [0, 0]) for _ in range(N_FOLDS)]
    fold_nk = [[0, 0] for _ in range(N_FOLDS)]
    for r in runs:
        r["fold"] = zlib.crc32(r["id"].encode()) % N_FOLDS
        fold_nk[r["fold"]][0] += 1
        fold_nk[r["fold"]][1] += int(r["y"])
        for key in set(r["path"]):
            c = folds[r["fold"]][key]
            c[0] += 1
            c[1] += int(r["y"])
    return {"id": t["id"], "N": t["n"], "K": t["k"], "states": states, "runs": runs,
            "folds": [dict(f) for f in folds], "fold_nk": fold_nk,
            "wrong_turn": wt[0].data() if wt else None}


def load_atlas() -> tuple[dict, list[dict], dict]:
    with relate.connect(str(ATLAS), read_only=True) as c:
        pats = {r["key"]: r.data() for r in c.execute(
            "MATCH (p:Pattern {kind: 'state'}) RETURN p.key AS key, p.mean_adv AS adv, p.n_tasks AS n_tasks, "
            "p.n_runs AS n, p.pooled_rate AS pooled, p.low_support AS low").fetchall()}
        runs = [r.data() for r in c.execute(
            "MATCH (r:Run {source: 'dataset'})-[:OF]->(t:Task) "
            "RETURN r.id AS id, t.id AS task, r.resolved AS y, r.model AS model, r.path AS path").fetchall()]
        meta = c.execute("MATCH (a:Atlas) RETURN a.n_runs AS runs, a.n_tasks AS tasks").single().data()
    for r in runs:
        r["path"] = r["path"].split(" > ")
    return pats, runs, meta


# ---------------------------------------------------------- graph scoring

def fold_counts(task: dict, key: str, fold: int) -> tuple[int, int]:
    """(runs, wins) at `key` in the task graph without this fold's runs."""
    n, k = task["states"].get(key, (0, 0))
    fn, fk = task["folds"][fold].get(key, (0, 0))
    return n - fn, k - fk


def fold_base(task: dict, fold: int) -> float:
    fn, fk = task["fold_nk"][fold]
    return (task["K"] - fk) / max(1, task["N"] - fn)


def fold_rate(task: dict, key: str, fold: int) -> float:
    """Smoothed success rate of `key` in the task graph built without this run's fold."""
    n, k = fold_counts(task, key, fold)
    base = fold_base(task, fold)
    return (k + SMOOTH * base) / (n + SMOOTH)


def atlas_adv(pats: dict, key: str) -> float:
    p = pats.get(key)
    if not p or p["low"] or p["adv"] is None:
        return 0.0
    return p["adv"]


# ---------------------------------------------------------------- features

def prefix_features(path: list[str], k: int) -> dict:
    pre = path[1:k + 1]
    acts = Counter(parse_key(s)["action"] for s in pre)
    errors = sum(parse_key(s)["X"] for s in pre)
    last = parse_key(pre[-1])
    return {
        "bag": [acts.get(a, 0) for a in ACTIONS] + [errors],
        "heur": [errors, last["X"], int(last["E"] == 1 and last["R"] == 0)],
    }


# ------------------------------------------------------------------ metrics

def auroc(y, s) -> float | None:
    y = np.asarray(y)
    if y.min() == y.max():
        return None
    return float(roc_auc_score(y, s))


def summarize(rows: list[dict], method: str, rng: np.random.Generator) -> dict:
    """rows: dicts with task, y, score, prob. Pooled + within-task AUROC, accuracy, bootstrap CIs."""
    by = defaultdict(list)
    groups = defaultdict(list)
    for r in rows:
        by[r["task"]].append(r)
        groups[(r["task"], r["fold"])].append(r)
    tasks = sorted(by)
    # Within-task AUROC: average over (task, fold) groups -- inside a group every
    # run was scored by the same graph, so no label can leak into its own score.
    per_group = {}
    for g, rr in groups.items():
        a = auroc([r["y"] for r in rr], [r["score"] for r in rr])
        if a is not None:
            per_group[g] = a
    per_task = {}
    for t in tasks:
        vals = [a for (tt, _), a in per_group.items() if tt == t]
        if vals:
            per_task[t] = float(np.mean(vals))
    y = np.array([r["y"] for r in rows])
    s = np.array([r["score"] for r in rows])
    p = np.array([r["prob"] for r in rows])
    idx = {t: np.array([i for i, r in enumerate(rows) if r["task"] == t]) for t in tasks}
    pooled, within, acc = [], [], []
    wt_tasks = [t for t in tasks if t in per_task]
    for _ in range(N_BOOT):
        bt = rng.choice(len(tasks), len(tasks))
        ii = np.concatenate([idx[tasks[b]] for b in bt])
        a = auroc(y[ii], s[ii])
        if a is not None:
            pooled.append(a)
        acc.append(float(((p[ii] >= 0.5) == y[ii]).mean()))
        bw = rng.choice(len(wt_tasks), len(wt_tasks))
        within.append(float(np.mean([per_task[wt_tasks[b]] for b in bw])))
    ci = lambda xs: [round(float(np.percentile(xs, 2.5)), 4), round(float(np.percentile(xs, 97.5)), 4)]
    return {
        "method": method, "n_runs": len(rows), "n_tasks": len(tasks), "n_tasks_within": len(per_task),
        "auroc_pooled": round(auroc(y, s), 4), "auroc_pooled_ci": ci(pooled),
        "auroc_within_task": round(float(np.mean(list(per_task.values()))), 4), "auroc_within_task_ci": ci(within),
        "n_task_fold_groups": len(per_group),
        "accuracy": round(float(((p >= 0.5) == y).mean()), 4), "accuracy_ci": ci(acc),
    }


# ----------------------------------------------------------- early stopping

def early_stop(tasks: list[dict], pats: dict, thresholds=(0.02, 0.05, 0.10)) -> dict:
    out = {"within_task": [], "cross_task": []}
    tot_steps = sum(len(r["path"]) - 1 for t in tasks for r in t["runs"])
    tot_cost = sum(sum(r["costs"] or []) for t in tasks for r in t["runs"])
    tot_wins = sum(r["y"] for t in tasks for r in t["runs"])
    for mode in ("within_task", "cross_task"):
        for thr in thresholds:
            saved_steps = saved_cost = lost = killed = 0
            for t in tasks:
                for r in t["runs"]:
                    kill = None
                    for i, key in enumerate(r["path"][1:], start=1):
                        if key == START:
                            continue
                        if mode == "within_task":
                            n, k = fold_counts(t, key, r["fold"])
                            dead = n >= DEAD_SUPPORT and k / n < thr
                        else:
                            p = pats.get(key)
                            dead = bool(p) and p["n"] >= DEAD_SUPPORT and p["pooled"] < thr
                        if dead:
                            kill = i
                            break
                    if kill is None:
                        continue
                    killed += 1
                    saved_steps += len(r["path"]) - 1 - kill
                    saved_cost += sum((r["costs"] or [])[kill:])
                    lost += r["y"]
            out[mode].append({
                "threshold": thr, "runs_killed": killed,
                "steps_saved_pct": round(100 * saved_steps / tot_steps, 2),
                "tokens_saved_pct": round(100 * saved_cost / tot_cost, 2) if tot_cost else None,
                "wins_lost_pct": round(100 * lost / tot_wins, 2),
                "wins_lost": lost,
            })
    out["totals"] = {"runs": sum(len(t["runs"]) for t in tasks), "steps": tot_steps, "wins": tot_wins,
                     "token_proxy": "characters read + written per step / 4"}
    return out


# ---------------------------------------------------------------- headlines

def headlines(tasks: list[dict], stop: dict) -> dict:
    """Candidate headline numbers, all on held-out test tasks, LOO within task."""
    after_dead = total = 0
    dead_step_failed, wasted_failed = [], []
    failed_dead = failed = 0
    for t in tasks:
        for r in t["runs"]:
            steps = len(r["path"]) - 1
            total += steps
            kill = None
            for i, key in enumerate(r["path"][1:], start=1):
                n, k = fold_counts(t, key, r["fold"])
                if n >= DEAD_SUPPORT and k / n < 0.05:
                    kill = i
                    break
            if not r["y"]:
                failed += 1
            if kill is not None:
                after_dead += steps - kill
                if not r["y"]:
                    failed_dead += 1
                    dead_step_failed.append(kill)
                    wasted_failed.append(steps - kill)
    # Wrong turns: failed runs that took the worse branch at their task's wrong turn.
    wt_failed = wt_early = wt_total_failed = 0
    wt_steps = []
    for t in tasks:
        w = t["wrong_turn"]
        if not w:
            continue
        for r in t["runs"]:
            if r["y"]:
                continue
            wt_total_failed += 1
            p = r["path"]
            hit = next((i + 1 for i in range(len(p) - 1) if p[i] == w["key"] and p[i + 1] == w["bad"]), None)
            if hit:
                wt_failed += 1
                wt_steps.append(hit)
                wt_early += hit <= 5
    best = None
    for row in stop["within_task"]:
        if row["wins_lost_pct"] <= 2.0 and (best is None or row["steps_saved_pct"] > best["steps_saved_pct"]):
            best = row
    return {
        "pct_steps_after_point_of_no_return": {
            "value": round(100 * after_dead / total, 1),
            "how": "Held-out test tasks. For each run, the first step entering a state where <5% of the task's runs "
                   "OUTSIDE the run's fold resolved (>=10 runs). Steps after that / all steps.",
            "cypher": "queries/06_point_of_no_return.cypher"},
        "pct_failed_runs_past_no_return": {
            "value": round(100 * failed_dead / failed, 1),
            "how": "Share of failed test runs that entered a point-of-no-return state before they ended."},
        "median_step_failed_runs_became_dead": {
            "value": statistics.median(dead_step_failed) if dead_step_failed else None,
            "how": "Median step at which failed test runs first entered a point-of-no-return state."},
        "median_steps_wasted_after_no_return": {
            "value": statistics.median(wasted_failed) if wasted_failed else None,
            "how": "Median steps a failed run kept going after its point of no return."},
        "wrong_turn_failed_runs": {
            "tasks_with_wrong_turn": sum(1 for t in tasks if t["wrong_turn"]),
            "failed_runs_in_those_tasks": wt_total_failed,
            "took_bad_branch": wt_failed,
            "pct_took_bad_branch": round(100 * wt_failed / wt_total_failed, 1) if wt_total_failed else None,
            "pct_of_those_within_first_5_steps": round(100 * wt_early / wt_failed, 1) if wt_failed else None,
            "median_step": statistics.median(wt_steps) if wt_steps else None,
            "cypher": "queries/01_wrong_turn.cypher"},
        "early_stop_at_most_2pct_wins_lost": best,
    }


# --------------------------------------------------------------------- main

def _llm_rows(k: int) -> dict:
    cache = RESULTS / "baselines_llm_cache.json"
    if not cache.exists():
        return {}
    d = json.loads(cache.read_text())
    return {rid: v for rid, v in d.get(str(k), {}).items() if v is not None}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    rng = np.random.default_rng(SEED)
    split = manifest()["split"]
    test = sorted(t for t, s in split.items() if s == "test")
    with ProcessPoolExecutor(8) as ex:
        tasks = list(ex.map(load_task, test))
    pats, train_runs, meta = load_atlas()
    print(f"test tasks {len(tasks)}  test runs {sum(len(t['runs']) for t in tasks)}  "
          f"atlas: {meta['tasks']} train tasks, {meta['runs']} runs")

    if args.quick:
        rows = []
        for t in tasks:
            for r in t["runs"]:
                if len(r["path"]) - 1 > 5:
                    s = fold_rate(t, r["path"][5], r["fold"])
                    rows.append({"task": t["id"], "fold": r["fold"], "y": int(r["y"]), "score": s, "prob": s})
        global N_BOOT
        N_BOOT = 200
        res = summarize(rows, "graph_within_task_state", rng)
        print(f"k=5 within-task AUROC {res['auroc_within_task']} {res['auroc_within_task_ci']}  "
              f"pooled {res['auroc_pooled']} {res['auroc_pooled_ci']}  (recomputed from data/tasks/*.rl)")
        return

    model_rate = {}
    by_model = defaultdict(list)
    for r in train_runs:
        by_model[r["model"]].append(r["y"])
    model_rate = {m: sum(v) / len(v) for m, v in by_model.items()}
    train_base = sum(r["y"] for r in train_runs) / len(train_runs)

    results = {"meta": {
        "test_tasks": len(tasks), "test_runs": sum(len(t["runs"]) for t in tasks),
        "train_tasks": meta["tasks"], "train_runs": meta["runs"], "ks": KS, "bootstrap": N_BOOT,
        "smoothing_pseudo_runs": SMOOTH, "split_seed": 7,
        "within_task_protocol": "5-fold cross-fitting per task; within-task AUROC averaged over (task, fold) groups",
        "note": "Only runs still going after k steps are scored. AUROC = resolve vs not. "
                "Within-task AUROC averages per-task AUROC (task difficulty cannot help).",
    }, "by_k": {}}

    for k in KS:
        # learned baselines: fit on train runs (from the atlas)
        tr = [r for r in train_runs if len(r["path"]) - 1 > k]
        Xb = np.array([prefix_features(r["path"], k)["bag"] for r in tr])
        Xh = np.array([prefix_features(r["path"], k)["heur"] for r in tr])
        ytr = np.array([int(r["y"]) for r in tr])
        lr_bag = LogisticRegression(max_iter=2000).fit(Xb, ytr)
        lr_heur = LogisticRegression(max_iter=2000).fit(Xh, ytr)

        rows = defaultdict(list)
        llm = _llm_rows(k)
        for t in tasks:
            for r in t["runs"]:
                if len(r["path"]) - 1 <= k:
                    continue
                y = int(r["y"])
                key = r["path"][k]
                fo = r["fold"]
                base = fold_base(t, fo)
                f = prefix_features(r["path"], k)
                s_state = fold_rate(t, key, fo)
                s_path = float(np.mean([fold_rate(t, x, fo) for x in r["path"][1:k + 1]]))
                a_state = atlas_adv(pats, key)
                a_path = float(np.mean([atlas_adv(pats, x) for x in r["path"][1:k + 1]]))
                pb = float(lr_bag.predict_proba([f["bag"]])[0, 1])
                ph = float(lr_heur.predict_proba([f["heur"]])[0, 1])
                pm = model_rate.get(r["model"], train_base)
                common = {"task": t["id"], "fold": fo, "y": y, "id": r["id"]}
                rows["graph_within_task_state"].append({**common, "score": s_state, "prob": s_state})
                rows["graph_within_task_path"].append({**common, "score": s_path, "prob": s_path})
                rows["graph_cross_task_atlas_state"].append({**common, "score": a_state, "prob": min(1, max(0, train_base + a_state))})
                rows["graph_cross_task_atlas_path"].append({**common, "score": a_path, "prob": min(1, max(0, train_base + a_path))})
                rows["baseline_task_base_rate"].append({**common, "score": base, "prob": base})
                rows["baseline_model_identity"].append({**common, "score": pm, "prob": pm})
                rows["baseline_heuristics_lr"].append({**common, "score": ph, "prob": ph})
                rows["baseline_bag_of_actions_lr"].append({**common, "score": pb, "prob": pb})
                if r["id"] in llm:
                    rows["baseline_llm_haiku"].append({**common, "score": llm[r["id"]], "prob": llm[r["id"]]})
        out = {}
        for m, rr in rows.items():
            out[m] = summarize(rr, m, rng)
        # LLM baseline is on a subset: compare the graph on exactly that subset.
        if rows.get("baseline_llm_haiku"):
            ids = {r["id"] for r in rows["baseline_llm_haiku"]}
            sub = [r for r in rows["graph_within_task_state"] if r["id"] in ids]
            out["graph_within_task_state_on_llm_subset"] = summarize(sub, "graph_within_task_state_on_llm_subset", rng)
        results["by_k"][str(k)] = out
        print(f"\nk={k}")
        for m, r in out.items():
            print(f"  {m:40s} within {r['auroc_within_task']:.3f} {r['auroc_within_task_ci']}  "
                  f"pooled {r['auroc_pooled']:.3f} {r['auroc_pooled_ci']}  acc {r['accuracy']:.3f}  n={r['n_runs']}")

    stop = early_stop(tasks, pats)
    heads = headlines(tasks, stop)
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "metrics.json").write_text(json.dumps(results, indent=1))
    (RESULTS / "early_stop.json").write_text(json.dumps(stop, indent=1))
    existing = {}
    hp = RESULTS / "headlines.json"
    if hp.exists():
        existing = {k: v for k, v in json.loads(hp.read_text()).items() if k.startswith("lift")}
    (RESULTS / "headlines.json").write_text(json.dumps({**heads, **existing}, indent=1))
    print("\nearly stop", json.dumps(stop, indent=1))
    print("\nheadlines", json.dumps(heads, indent=1))


if __name__ == "__main__":
    main()
