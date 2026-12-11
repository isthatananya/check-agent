// 08 -- What is in the atlas (and how many live runs have merged in).   store: data/atlas.rl
MATCH (a:Atlas)
OPTIONAL MATCH (p:Pattern)
WITH a, count(p) AS patterns
OPTIONAL MATCH ()-[l:LEADS_TO]->()
WITH a, patterns, count(l) AS transitions
OPTIONAL MATCH (d:Pattern {dead: true})
RETURN a.n_tasks AS tasks, a.n_source_runs AS dataset_runs, a.n_live_runs AS live_runs,
       a.n_runs AS total_runs, patterns, transitions, count(d) AS dead_patterns;
