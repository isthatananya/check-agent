"""Build the atlas (data/atlas.rl) from the train-split task graphs.

1. Read each train task store through Relate (read-only): task base rate,
   per-state stats, per-transition stats, and within-task behaviour splits
   (all computed by Cypher in the task store).
2. Load them into the atlas as Pattern -[:SEEN_IN {n, n_resolved, adv}]-> Task.
3. Cypher aggregates the cross-task effect: mean within-task advantage with a
   95% CI over tasks, pooled rate with a Wilson CI, dead flags, LEADS_TO.

Within-task advantage = (rate of runs at this pattern) - (that task's base
rate). Averaging it across tasks removes the "hard tasks make agents flail
AND fail" confound: every task is compared only with itself.

Usage: python -m checkagent.build_atlas [--split train]
"""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import relate

from .build_task_graphs import manifest, task_path
from .cypher import wilson
from .grammar import describe_key
from .relstore import compact

ROOT = Path(__file__).resolve().parent.parent
ATLAS = ROOT / "data" / "atlas.rl"

# Run-level behaviours: (label, predicate, comparison group). The within-task
# effect compares runs in the group WITH the behaviour against runs in the
# same group, same task, WITHOUT it. All predicates are Cypher over the states
# a run visited.
EDITED = "EXISTS { (r)-[:VISITS]->(:State {E: 1}) }"
ALL = "true"
BEHAVIORS = {
    "reproduced_before_editing": (
        "Saw the bug fail in a script before the first source edit (among runs that edited)",
        "EXISTS { (r)-[:VISITS]->(:State {R: 1}) }", EDITED),
    "ran_script_before_editing": (
        "Ran any script before the first source edit (among runs that edited)",
        "EXISTS { (r)-[:VISITS]->(:State {action: 'run_repro', E: 0}) }", EDITED),
    "verified_after_edit": (
        "After the last source edit, a test or script came back clean (among runs that edited)",
        "EXISTS { (r)-[:VISITS]->(:State {P: 1}) }", EDITED),
    "ran_test_suite": (
        "Ran the project's test runner (pytest, unittest, tox)",
        "EXISTS { (r)-[:VISITS]->(:State {T: 1}) }", ALL),
    "rejected_edit": (
        "Had an edit rejected for syntax errors",
        "EXISTS { (r)-[:VISITS]->(:State {action: 'edit', X: 1}) }", ALL),
    "edited_tests_or_scripts": (
        "Edited a test file or its own scratch script",
        "EXISTS { (r)-[:VISITS]->(:State {action: 'edit_test'}) }", ALL),
    "never_edited_source": (
        "Never edited a source file",
        "NOT EXISTS { (r)-[:VISITS]->(:State {E: 1}) }", ALL),
    "submitted_after_error": (
        "Submitted right after a step that ended in an error (among runs that submitted)",
        "EXISTS { MATCH (r)-[v1:VISITS]->(:State {X: 1}), (r)-[v2:VISITS]->(:State {action: 'submit'}) "
        "WHERE v2.step = v1.step + 1 }",
        "EXISTS { (r)-[:VISITS]->(:State {action: 'submit'}) }"),
}

READ_TASK = "MATCH (t:Task) RETURN t.id AS id, t.n_runs AS n, t.n_resolved AS k, t.base_rate AS base"
READ_STATES = "MATCH (s:State) RETURN s.key AS key, s.n_runs AS n, s.n_resolved AS k, s.adv AS adv"
READ_RUNS = ("MATCH (r:Run)-[v:VISITS]->(s:State) WITH r, collect({i: v.step, k: s.key}) AS seq "
             "RETURN r.id AS id, r.resolved AS resolved, r.model AS model, r.n_steps AS n_steps, r.cost AS cost, seq")
READ_NEXT = ("MATCH (a:State)-[e:NEXT]->(b:State) "
             "RETURN a.key AS a, e.action AS action, b.key AS b, e.n AS n, e.n_resolved AS k, e.adv AS adv")


def behavior_split(pred: str, group: str) -> str:
    return f"""
MATCH (t:Task) MATCH (r:Run)
WHERE {group}
WITH t, r, {pred} AS f
WITH t, f, count(r) AS n, count(CASE WHEN r.resolved THEN 1 END) AS k
RETURN f, n, k, toFloat(k)/n AS rate
"""


def read_task(task: str) -> dict:
    with relate.connect(str(task_path(task)), read_only=True) as c:
        t = c.execute(READ_TASK).single().data()
        states = [r.data() for r in c.execute(READ_STATES).fetchall()]
        nxt = [r.data() for r in c.execute(READ_NEXT).fetchall()]
        runs = []
        for r in c.execute(READ_RUNS).fetchall():
            d = r.data()
            d["path"] = [x["k"] for x in sorted(d.pop("seq"), key=lambda x: x["i"])]
            runs.append(d)
        beh = {}
        for name, (_, pred, group) in BEHAVIORS.items():
            rows = {r["f"]: r.data() for r in c.execute(behavior_split(pred, group)).fetchall()}
            w, wo = rows.get(True), rows.get(False)
            if w and wo and w["n"] >= 3 and wo["n"] >= 3:
                beh[name] = {"n": w["n"], "k": w["k"], "n_without": wo["n"], "k_without": wo["k"],
                             "adv": w["rate"] - wo["rate"]}
    return {"task": t, "states": states, "next": nxt, "behaviors": beh, "runs": runs}


SCHEMA = [
    "CREATE CONSTRAINT pattern_key IF NOT EXISTS FOR (p:Pattern) REQUIRE p.key IS UNIQUE",
    "CREATE CONSTRAINT atlas_task_id IF NOT EXISTS FOR (t:Task) REQUIRE t.id IS UNIQUE",
    "CREATE CONSTRAINT atlas_run_id IF NOT EXISTS FOR (r:Run) REQUIRE r.id IS UNIQUE",
]

LOAD_TASKS = """
UNWIND $tasks AS t
MERGE (x:Task {id: t.id})
SET x.n_runs = t.n, x.n_resolved = t.k, x.base_rate = t.base, x.split = t.split
"""

# Source runs are kept in the atlas with their state path, so baselines and the
# live loop work from atlas.rl alone. Live runs are appended the same way.
LOAD_RUNS = """
UNWIND $runs AS r
MERGE (x:Run {id: r.id})
SET x.task = r.task, x.resolved = r.resolved, x.model = r.model, x.n_steps = r.n_steps,
    x.cost = r.cost, x.path = r.path, x.source = 'dataset'
WITH x, r
MATCH (t:Task {id: r.task})
MERGE (x)-[:OF]->(t)
"""

LOAD_SEEN = """
UNWIND $rows AS r
MERGE (p:Pattern {key: r.key})
ON CREATE SET p.kind = r.kind, p.label = r.label, p.from = r.from, p.to = r.to, p.action = r.action
WITH p, r
MATCH (t:Task {id: r.task})
MERGE (p)-[s:SEEN_IN]->(t)
SET s.n = r.n, s.n_resolved = r.k, s.adv = r.adv, s.n_without = r.n_without, s.k_without = r.k_without
"""

# Cross-task aggregation, all in Cypher.
# Only tasks where the pattern has support >= 3 runs count toward mean_adv.
AGGREGATE = f"""
MATCH (p:Pattern)-[s:SEEN_IN]->(t:Task)
WITH p, sum(s.n) AS n_runs, sum(s.n_resolved) AS n_res,
     collect(CASE WHEN s.n >= 3 THEN s.adv END) AS advs
WITH p, n_runs, n_res, advs, size(advs) AS n_tasks,
     toFloat(n_res)/n_runs AS pooled
WITH p, n_runs, n_res, n_tasks, pooled, advs,
     CASE WHEN n_tasks > 0 THEN reduce(a = 0.0, x IN advs | a + x) / n_tasks END AS mean_adv
WITH p, n_runs, n_res, n_tasks, pooled, mean_adv,
     CASE WHEN n_tasks > 1 THEN sqrt(reduce(a = 0.0, x IN advs | a + (x - mean_adv)^2) / (n_tasks - 1)) END AS sd
SET p.n_runs = n_runs, p.n_resolved = n_res, p.n_tasks = n_tasks,
    p.pooled_rate = pooled,
    p.pooled_ci_lo = {wilson('pooled', 'n_runs', 'lo')}, p.pooled_ci_hi = {wilson('pooled', 'n_runs', 'hi')},
    p.mean_adv = mean_adv,
    p.ci_lo = CASE WHEN sd IS NULL THEN NULL ELSE mean_adv - 1.96 * sd / sqrt(n_tasks) END,
    p.ci_hi = CASE WHEN sd IS NULL THEN NULL ELSE mean_adv + 1.96 * sd / sqrt(n_tasks) END,
    p.low_support = n_runs < 10 OR n_tasks < 3,
    p.dead = n_runs >= 10 AND pooled < 0.05,
    p.live_n = coalesce(p.live_n, 0), p.live_resolved = coalesce(p.live_resolved, 0)
"""

LEADS_TO = """
MATCH (tp:Pattern {kind: 'transition'})
MATCH (a:Pattern {key: tp.from}), (b:Pattern {key: tp.to})
MERGE (a)-[l:LEADS_TO {action: tp.action}]->(b)
SET l.n = tp.n_runs, l.n_resolved = tp.n_resolved, l.n_tasks = tp.n_tasks,
    l.mean_adv = tp.mean_adv, l.ci_lo = tp.ci_lo, l.ci_hi = tp.ci_hi,
    l.pooled_rate = tp.pooled_rate, l.low_support = tp.low_support
"""

META = """
MATCH (t:Task)
WITH count(t) AS n_tasks, sum(t.n_runs) AS n_runs
MERGE (a:Atlas {id: 'atlas'})
SET a.n_tasks = n_tasks, a.n_runs = n_runs + coalesce(a.n_live_runs, 0),
    a.n_source_runs = n_runs, a.n_live_runs = coalesce(a.n_live_runs, 0),
    a.dataset = 'nebius/SWE-agent-trajectories', a.grammar = 'R{r}E{e}T{t}P{p}|action|X{x}'
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="train")
    ap.add_argument("--out", default=str(ATLAS))
    args = ap.parse_args()
    m = manifest()
    tasks = sorted(t for t, s in m["split"].items() if s == args.split)
    with ProcessPoolExecutor(8) as ex:
        data = list(ex.map(read_task, tasks))

    out = Path(args.out)
    if out.exists():
        out.unlink()
    rows = []
    for d in data:
        tid = d["task"]["id"]
        for s in d["states"]:
            rows.append({"key": s["key"], "kind": "state", "label": describe_key(s["key"]), "task": tid,
                         "n": s["n"], "k": s["k"], "adv": s["adv"], "from": None, "to": None, "action": None,
                         "n_without": None, "k_without": None})
        for e in d["next"]:
            rows.append({"key": f"{e['a']} >{e['action']}> {e['b']}", "kind": "transition",
                         "label": f"{describe_key(e['a'])}  then  {e['action']}", "task": tid,
                         "n": e["n"], "k": e["k"], "adv": e["adv"], "from": e["a"], "to": e["b"],
                         "action": e["action"], "n_without": None, "k_without": None})
        for name, b in d["behaviors"].items():
            rows.append({"key": f"behavior:{name}", "kind": "behavior", "label": BEHAVIORS[name][0], "task": tid,
                         "n": b["n"], "k": b["k"], "adv": b["adv"], "from": None, "to": None, "action": None,
                         "n_without": b["n_without"], "k_without": b["k_without"]})

    with relate.connect(str(out)) as c:
        for s in SCHEMA:
            c.execute(s)
        c.autocommit = False
        c.execute(LOAD_TASKS, {"tasks": [{**d["task"], "split": args.split} for d in data]})
        for i in range(0, len(rows), 5000):
            c.execute(LOAD_SEEN, {"rows": rows[i:i + 5000]})
        # path is stored as one ' > '-joined string of state keys (compact on disk).
        runs = [{**r, "path": " > ".join(r["path"]), "task": d["task"]["id"]} for d in data for r in d["runs"]]
        for i in range(0, len(runs), 2000):
            c.execute(LOAD_RUNS, {"runs": runs[i:i + 2000]})
        c.commit()
        c.autocommit = True
        c.execute(AGGREGATE)
        c.execute(LEADS_TO)
        c.execute(META)
        meta = c.execute("MATCH (a:Atlas) RETURN a.n_tasks AS tasks, a.n_runs AS runs").single().data()
        counts = c.execute("MATCH (p:Pattern) RETURN p.kind AS kind, count(*) AS n").fetchall()
        top = c.execute("""MATCH (p:Pattern {kind: 'behavior'})
                           RETURN p.key AS key, p.n_tasks AS tasks, round(p.mean_adv, 3) AS adv,
                                  round(p.ci_lo, 3) AS lo, round(p.ci_hi, 3) AS hi
                           ORDER BY adv DESC""").fetchall()
    compact(out)
    print(meta, [r.data() for r in counts], f"{out.stat().st_size / 1e6:.1f} MB")
    for r in top:
        print(r.data())


if __name__ == "__main__":
    main()
