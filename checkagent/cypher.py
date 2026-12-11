"""Cypher that derives every number in a task graph.

Python only loads raw facts (Task, Run, State keys, VISITS with step).
Everything else -- rates, Wilson CIs, advantage, NEXT edges, dead states and
the wrong turn -- is computed inside Relate by the statements below.
"""

# Wilson 95% interval as a Cypher expression over p (rate) and n (support).
def wilson(p: str, n: str, side: str) -> str:
    sign = "-" if side == "lo" else "+"
    return (f"(({p}) + 3.8416/(2.0*{n}) {sign} 1.96*sqrt(({p})*(1-({p}))/{n} + 3.8416/(4.0*{n}*{n})))"
            f"/(1 + 3.8416/{n})")


SCHEMA = [
    "CREATE CONSTRAINT state_key IF NOT EXISTS FOR (s:State) REQUIRE s.key IS UNIQUE",
    "CREATE CONSTRAINT run_id IF NOT EXISTS FOR (r:Run) REQUIRE r.id IS UNIQUE",
    "CREATE CONSTRAINT task_id IF NOT EXISTS FOR (t:Task) REQUIRE t.id IS UNIQUE",
]

LOAD_TASK = "MERGE (t:Task {id: $id})"

LOAD_RUNS = """
UNWIND $runs AS r
MERGE (run:Run {id: r.id})
SET run.model = r.model, run.resolved = r.resolved, run.n_steps = r.n_steps, run.exit = r.exit,
    run.cost = r.cost, run.costs = r.costs, run.cmds = r.cmds
"""

LOAD_STATES = """
UNWIND $keys AS k
MERGE (s:State {key: k.key})
SET s.id = 'state:' + k.key, s.label = k.label, s.action = k.action,
    s.R = k.R, s.E = k.E, s.T = k.T, s.P = k.P, s.X = k.X
"""

LOAD_VISITS = """
UNWIND $visits AS v
MATCH (run:Run {id: v.run}), (s:State {key: v.key})
MERGE (run)-[:VISITS {step: v.step}]->(s)
"""

TASK_STATS = f"""
MATCH (r:Run)
WITH count(r) AS n, count(CASE WHEN r.resolved THEN 1 END) AS k
MATCH (t:Task)
WITH t, n, k, toFloat(k)/n AS p
SET t.n_runs = n, t.n_resolved = k, t.base_rate = p,
    t.ci_lo = {wilson('p', 'n', 'lo')}, t.ci_hi = {wilson('p', 'n', 'hi')}
"""

STATE_STATS = f"""
MATCH (t:Task)
MATCH (s:State)<-[:VISITS]-(r:Run)
WITH t, s, count(DISTINCT r) AS n, count(DISTINCT CASE WHEN r.resolved THEN r.id END) AS k
WITH t, s, n, k, toFloat(k)/n AS p
SET s.n_runs = n, s.n_resolved = k, s.rate = p, s.adv = p - t.base_rate,
    s.ci_lo = {wilson('p', 'n', 'lo')}, s.ci_hi = {wilson('p', 'n', 'hi')},
    s.low_support = n < 5,
    s.dead = n >= 10 AND p < 0.05
"""

NEXT_EDGES = f"""
MATCH (t:Task)
MATCH (a:State)<-[v1:VISITS]-(r:Run)-[v2:VISITS]->(b:State)
WHERE v2.step = v1.step + 1
WITH t, a, b, b.action AS act, collect(DISTINCT r) AS rs
WITH t, a, b, act, size(rs) AS n, size([x IN rs WHERE x.resolved]) AS k
WITH t, a, b, act, n, k, toFloat(k)/n AS p
MERGE (a)-[e:NEXT {{action: act}}]->(b)
SET e.n = n, e.n_resolved = k, e.rate = p, e.adv = p - t.base_rate,
    e.ci_lo = {wilson('p', 'n', 'lo')}, e.ci_hi = {wilson('p', 'n', 'hi')},
    e.low_support = n < 5
"""

# The wrong turn: the state whose well-supported children split the most,
# kept only when the best and worst child CIs do not overlap.
WRONG_TURN = """
MATCH (t:Task)
MATCH (s:State)-[e:NEXT]->(c:State)
WHERE e.n >= 5
WITH t, s, collect({e: e, key: c.key}) AS kids
WHERE size(kids) >= 2
WITH t, s,
     reduce(b = kids[0], x IN kids | CASE WHEN x.e.rate > b.e.rate THEN x ELSE b END) AS best,
     reduce(w = kids[0], x IN kids | CASE WHEN x.e.rate < w.e.rate THEN x ELSE w END) AS worst
WHERE best.e.ci_lo > worst.e.ci_hi
WITH t, s, best, worst, best.e.rate - worst.e.rate AS gap
ORDER BY gap DESC, s.n_runs DESC
LIMIT 1
MERGE (s)-[w:WRONG_TURN]->(t)
SET w.gap = gap, w.support = s.n_runs,
    w.good_action = best.e.action, w.good_next = best.key, w.good_rate = best.e.rate, w.good_n = best.e.n,
    w.bad_action = worst.e.action, w.bad_next = worst.key, w.bad_rate = worst.e.rate, w.bad_n = worst.e.n
"""

DERIVE = [TASK_STATS, STATE_STATS, NEXT_EDGES, WRONG_TURN]
