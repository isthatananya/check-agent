// 11 -- Explain one state inside one task.              store: data/tasks/<task>.rl
// Input $state. Runs of this task that reached it, how many won, the Wilson 95% CI,
// the advantage over the task's base rate, and every next step taken from it.
// Run: relate query -d data/tasks/ByteInternet__pip-install-privates-20.rl --read-only --param state='"R0E1T0P0|edit|X1"' < queries/11_explain_in_task.cypher
MATCH (t:Task)
MATCH (s:State {key: $state})
OPTIONAL MATCH (s)-[e:NEXT]->(n:State)
WITH t, s, e, n ORDER BY e.rate DESC
WITH t, s, collect(CASE WHEN e IS NULL THEN NULL ELSE {
       action: e.action, next_state: n.key, runs: e.n, resolved_runs: e.n_resolved,
       rate: round(e.rate, 3), ci: [round(e.ci_lo, 3), round(e.ci_hi, 3)]} END) AS moves
RETURN t.id AS task, round(t.base_rate, 3) AS task_base_rate, t.n_runs AS task_runs,
       s.key AS state, s.label AS meaning, s.n_runs AS runs, s.n_resolved AS resolved_runs,
       round(s.rate, 3) AS resolve_rate, [round(s.ci_lo, 3), round(s.ci_hi, 3)] AS resolve_rate_ci95,
       round(s.adv, 3) AS adv_vs_task_base_rate, s.dead AS point_of_no_return,
       moves AS next_moves
