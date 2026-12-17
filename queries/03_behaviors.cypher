// 03 -- Behaviours: does doing X change the odds, against the SAME task?   store: data/atlas.rl
// Each SEEN_IN edge holds one task's (rate with X) - (rate without X) among
// comparable runs; the pattern averages it over tasks with a 95% CI.
MATCH (p:Pattern {kind: 'behavior'})
RETURN replace(p.key, 'behavior:', '') AS behavior, p.label AS meaning,
       p.n_tasks AS tasks, p.n_runs AS runs_with_behavior,
       round(100 * p.mean_adv, 1) AS effect_pts,
       [round(100 * p.ci_lo, 1), round(100 * p.ci_hi, 1)] AS ci95_pts
ORDER BY effect_pts DESC;
