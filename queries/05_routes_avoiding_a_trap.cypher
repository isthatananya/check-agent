// 05 -- Winning routes that avoid a trap state.          store: data/tasks/<task>.rl
// Shortest NEXT route from the start to a submit that at least 30% of runs won from,
// never passing through the trap: the state losers stepped into at the wrong turn.
MATCH (:State)-[w:WRONG_TURN]->(:Task)
WITH w.bad_next AS avoid
MATCH p = SHORTEST 3 (a:State {key: 'start'})-[:NEXT]->+(g:State {action: 'submit'})
WHERE g.rate >= 0.3 AND g.n_runs >= 5 AND none(x IN nodes(p) WHERE x.key = avoid)
RETURN avoid AS trap, [x IN nodes(p) | x.key] AS route,
       [e IN relationships(p) | e.n] AS runs_per_hop, round(g.rate, 3) AS submit_rate;
