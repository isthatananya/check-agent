// 04 -- "I'm in this state. What did winning runs do next?"      store: data/atlas.rl
// Edit the state on the WITH line. Ranks next steps by within-task advantage.
WITH 'R0E1T0P0|edit|X1' AS state   // just edited source; the edit was rejected (syntax error)
MATCH (s:Pattern {kind: 'state', key: state})-[l:LEADS_TO]->(n:Pattern)
WHERE NOT l.low_support AND l.n_tasks >= 5
RETURN s.key AS from_state, round(s.mean_adv, 3) AS from_advantage,
       l.action AS next_action, n.key AS next_state,
       l.n AS runs, l.n_tasks AS tasks,
       round(l.mean_adv, 3) AS advantage, [round(l.ci_lo, 3), round(l.ci_hi, 3)] AS ci95
ORDER BY advantage DESC
LIMIT 8;
