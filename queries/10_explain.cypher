// 10 -- Explain one state, across tasks.                store: data/atlas.rl
// Input $state, e.g. "R0E1T0P0|edit|X1". Counts, pooled resolve rate, within-task
// advantage with its 95% CI, and what runs did next (well-supported moves only:
// >= 10 runs across >= 3 tasks), best first.
// Run: relate query -d data/atlas.rl --read-only --param state='"R0E1T0P0|edit|X1"' < queries/10_explain.cypher
MATCH (p:Pattern {kind: 'state', key: $state})
OPTIONAL MATCH (p)-[l:LEADS_TO]->(nxt:Pattern)
WHERE l.n >= 10 AND l.n_tasks >= 3
WITH p, l, nxt ORDER BY l.mean_adv DESC
WITH p, collect(CASE WHEN l IS NULL THEN NULL ELSE {
       action: l.action, next_state: nxt.key, runs: l.n, tasks: l.n_tasks, resolved_runs: l.n_resolved,
       adv: round(l.mean_adv, 3), ci: [round(l.ci_lo, 3), round(l.ci_hi, 3)]} END) AS moves
RETURN p.key AS state, p.label AS meaning,
       p.n_runs AS runs, p.n_resolved AS resolved_runs, p.n_tasks AS tasks,
       round(p.pooled_rate, 3) AS resolve_rate, [round(p.pooled_ci_lo, 3), round(p.pooled_ci_hi, 3)] AS resolve_rate_ci95,
       round(p.mean_adv, 3) AS adv_vs_task_base_rate, [round(p.ci_lo, 3), round(p.ci_hi, 3)] AS adv_ci95,
       p.dead AS point_of_no_return, p.low_support AS low_support,
       moves AS next_moves
