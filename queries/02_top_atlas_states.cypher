// 02 -- States that predict success or failure across tasks.     store: data/atlas.rl
// mean_adv = average over tasks of (rate at this state - that task's base rate).
// Comparing each task only with itself removes the task-difficulty confound.
MATCH (p:Pattern {kind: 'state'})
WHERE NOT p.low_support AND p.n_tasks >= 20
RETURN p.key AS state, p.label AS meaning, p.n_tasks AS tasks, p.n_runs AS runs,
       round(p.mean_adv, 3) AS within_task_advantage,
       [round(p.ci_lo, 3), round(p.ci_hi, 3)] AS ci95,
       round(p.pooled_rate, 3) AS pooled_rate, p.dead AS dead
ORDER BY within_task_advantage DESC;
