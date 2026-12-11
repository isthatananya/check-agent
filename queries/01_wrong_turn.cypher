// 01 -- The wrong turn of a task.                     store: data/tasks/<task>.rl
// The state where winning and losing runs split: its best and worst
// well-supported next steps (>= 5 runs each) have non-overlapping 95% CIs.
// Run: relate query -d data/tasks/bids-standard__pybids-492.rl --read-only < queries/01_wrong_turn.cypher
MATCH (s:State)-[w:WRONG_TURN]->(t:Task)
MATCH (s)-[good:NEXT {action: w.good_action}]->(g:State {key: w.good_next})
MATCH (s)-[bad:NEXT {action: w.bad_action}]->(b:State {key: w.bad_next})
RETURN t.id AS task,
       round(t.base_rate, 3) AS task_base_rate,
       s.key AS wrong_turn_state, s.label AS meaning, s.n_runs AS runs_reached_it,
       good.action AS winners_next, g.key AS winners_next_state, round(good.rate, 3) AS winners_rate,
       [round(good.ci_lo, 3), round(good.ci_hi, 3)] AS winners_ci, good.n AS winners_n,
       bad.action AS losers_next, b.key AS losers_next_state, round(bad.rate, 3) AS losers_rate,
       [round(bad.ci_lo, 3), round(bad.ci_hi, 3)] AS losers_ci, bad.n AS losers_n,
       round(w.gap, 3) AS gap;
