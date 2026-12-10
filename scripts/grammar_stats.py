"""Print merge statistics for the state grammar (used to tune it)."""
import gzip, json, statistics as st, collections, sys
from pathlib import Path
runs=[json.loads(l) for l in gzip.open(Path(__file__).parent.parent/'work/runs.jsonl.gz','rt')]
by=collections.defaultdict(list)
for r in runs: by[r['task']].append(r)
dist=[len({s[2] for s in r['steps']}) for r in runs]
steps=[len(r['steps']) for r in runs]
acts=collections.Counter(s[0] for r in runs for s in r['steps'])
frac3=[]; nstates=[]; visit3=[]
for t,rs in by.items():
    c=collections.Counter(k for r in rs for k in {s[2] for s in r['steps']})
    nstates.append(len(c)); frac3.append(sum(v>=3 for v in c.values())/len(c))
    tot=sum(c.values()); visit3.append(sum(v for v in c.values() if v>=3)/tot)
keys=collections.Counter(s[2] for r in runs for s in r['steps'])
print('runs',len(runs),'median steps',st.median(steps),'p90',sorted(steps)[int(.9*len(steps))])
print('distinct states/run median',st.median(dist),'p10',sorted(dist)[len(dist)//10],'p90',sorted(dist)[9*len(dist)//10])
print('states/task median',st.median(nstates),'| frac states w/ >=3 runs median',round(st.median(frac3),3),'| frac visits on states w/>=3 runs',round(st.median(visit3),3))
print('global distinct keys',len(keys))
print('actions',{a:round(v/sum(acts.values()),3) for a,v in acts.most_common()})
fl=lambda f: sum(1 for r in runs if any(s[2][f]=='1' for s in r['steps']))/len(runs)
print('R',round(fl(1),3),'E',round(fl(3),3),'T',round(fl(5),3),'P',round(fl(7),3))
for f,i in (('R',1),('E',3),('T',5),('P',7)):
    w=[r['resolved'] for r in runs if any(s[2][i]=='1' for s in r['steps'])]; wo=[r['resolved'] for r in runs if not any(s[2][i]=='1' for s in r['steps'])]
    print(f, 'rate with',round(sum(w)/max(1,len(w)),3),'without',round(sum(wo)/max(1,len(wo)),3))
