// 06 -- Points of no return and the steps spent after them.   store: data/tasks/<task>.rl
// dead = at least 10 runs reached the state and fewer than 5% of them resolved.
MATCH (r:Run)-[v:VISITS]->(s:State {dead: true})
WITH r, min(v.step) AS died_at
RETURN count(r) AS runs_that_entered_a_dead_state,
       count(CASE WHEN r.resolved THEN 1 END) AS of_which_won,
       round(avg(r.n_steps - died_at), 1) AS avg_steps_after_death,
       sum(r.n_steps - died_at) AS steps_after_death;
