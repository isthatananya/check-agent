// 07 -- Early warning: where were the losing runs at step k?   store: data/tasks/<task>.rl
// For every run still going at step k: the state it reached and that state's odds.
// The light is amber below the task base rate and red at a dead state.
WITH 5 AS k                        // steps into the run
MATCH (t:Task)
MATCH (r:Run)-[v:VISITS {step: k}]->(s:State)
RETURN r.id AS run, r.resolved AS resolved, s.key AS state_at_k,
       round(s.rate, 3) AS odds, round(s.adv, 3) AS vs_base,
       CASE WHEN s.dead THEN 'red' WHEN s.rate < t.base_rate THEN 'amber' ELSE 'green' END AS light
ORDER BY odds;
