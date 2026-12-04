"""Sequential evolutionary search. Persist completed rounds, never count a restart twice."""
from engine import *
import time
N_ROUNDS=2000
WIDTH_LONG=3
def evolve(name,files,propose_one,evaluate,fields):
    redirect(ROOT)
    key=data_hash([BASE/'longrun.py',BASE/'engine.py','s_inputs.npz',*files])
    cache=Path('u_'+name+'_'+key+'.jsonl')
    records=[]
    if cache.exists():
        data=cache.read_bytes()
        # An interrupted write can only affect the last line.
        if data and not data.endswith(b'\n'):
            data=data[:data.rfind(b'\n')+1];atomic(cache,data)
        records=[json.loads(line) for line in data.splitlines()]
    assert len(records)<=N_ROUNDS
    best=[];seen=set();rows=[];started=time.monotonic()
    with pool() as p,cache.open('a') as log:
        for n in range(1,N_ROUNDS+1):
            rng=np.random.default_rng([530212,1 if name=='axis' else 2,n])
            jobs=[propose_one(rng,n,k,best) for k in range(WIDTH_LONG)]
            for job in jobs:
                h=tuple(job.values());assert h not in seen;seen.add(h)
            if n<=len(records):
                group=records[n-1]
                assert [r['params'] for r in group]==jobs
            else:
                scores=list(p.map(evaluate,jobs))
                group=[dict(n=n,k=k,params=q,scores=list(map(float,s))) for k,(q,s) in enumerate(zip(jobs,scores))]
                log.write(json.dumps(group,allow_nan=False)+'\n');log.flush()
            best=sorted(best+group,key=lambda r:r['scores'][0])[:24]
            for r in group:
                rows.append([n,r['k'],*[r['params'][f] for f in jobs[0]],*np.round(r['scores'],9),best[0]['n'],best[0]['k']])
            if n%100==0 or n==1:
                save(name+'_2000.tsv.gz',['round','candidate',*jobs[0],*fields,'best_round','best_candidate'],rows)
                print(name,n,best[0]['n'],best[0]['k'],np.round(best[0]['scores'],5),round(time.monotonic()-started,1),flush=True)
    assert len(seen)==WIDTH_LONG*N_ROUNDS
    return best
