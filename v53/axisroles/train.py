"""중단한 회차에서 재개하며 고정 후보의 검사를 마지막에만 실행한다."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import platform
import time

import numpy as np
import scipy

from role_inputs import atomic, digest, measured, prepare
from role_model import BLOCKS, design, evaluate, fit, folds, pair_design, proposal
from role_report import report

ROUNDS=2000
WIDTH=3


def setup(d):
    family=d['family']; dev=d['dev']
    _,ids,count=np.unique(family[dev],return_inverse=True,return_counts=True)
    d['family_weight']=np.zeros(len(family))
    d['family_weight'][dev]=1./count[ids]
    d['primary_peak']=d['x'][:,[0,1,2,3,4,6]].max(1)
    groups=[folds(family,rep) for rep in range(4)]
    for g in groups:
        for f in range(3):
            assert set(family[dev&(g!=f)]).isdisjoint(family[dev&(g==f)])
    return groups


def read_checkpoint(log):
    if not log.is_file(): return []
    with log.open('rb+') as f:
        raw=f.read()
        if raw and not raw.endswith(b'\n'):
            end=raw.rfind(b'\n')+1
            f.truncate(end)
            raw=raw[:end]
    rows=[json.loads(line) for line in raw.splitlines()]
    for index,row in enumerate(rows):
        if (row['round'],row['index'])!=divmod(index,WIDTH):
            raise ValueError('checkpoint has an unexpected trial order')
    return rows


def search(d, private, groups, limit):
    log=private/'trials.jsonl'
    rows=read_checkpoint(log)
    start=time.monotonic()
    with log.open('a') as fp:
        for n in range(len(rows)//WIDTH,min(limit,ROUNDS)):
            before=rows[:n*WIDTH]
            for k in range(WIDTH):
                p=proposal(n,k,before)
                if n*WIDTH+k < len(rows):
                    if p!=rows[n*WIDTH+k]['p']: raise ValueError('proposal changed')
                    continue
                loss,metrics,signature,weights=evaluate(d,p,groups[0],0)
                row=dict(round=n,index=k,p=p,loss=loss,metrics=metrics,
                         prediction_sha256=signature,fold_prices=weights)
                fp.write(json.dumps(row,allow_nan=False,separators=(',',':'))+'\n')
                fp.flush()
                os.fsync(fp.fileno())
                rows.append(row)
            if (n+1)%16==0 or n<2:
                best=min(rows,key=lambda r:r['loss'])
                atomic(private/'best.json',best)
                print(f'{n+1}/{ROUNDS}회차, 설정 {len(rows)}, 개발 최저 {best["loss"]:.5f}, {time.monotonic()-start:.1f}초',flush=True)
    return rows


def run(args):
    args.cache.mkdir(parents=True,exist_ok=True)
    with (args.cache/'prepare.lock').open('a') as preparing:
        fcntl.flock(preparing,fcntl.LOCK_EX)
        private=measured(args.exe,args.cache)
    print('체크포인트',private,flush=True)
    with (private/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        d=prepare(args.exe,private)
        groups=setup(d)
        rows=search(d,private,groups,args.rounds)
        if len(rows)!=WIDTH*ROUNDS: return
        unique=len({json.dumps(r['p'],sort_keys=True) for r in rows})
        assert unique==len(rows)
        frozen_path=private/'frozen.json'
        if not frozen_path.exists():
            # At most one candidate per distinct OOF prediction reaches
            # confirmation. The final ordering never reads blocked charts.
            seen=set(); shortlist=[]
            for r in sorted(rows,key=lambda a:a['loss']):
                if r['prediction_sha256'] in seen: continue
                seen.add(r['prediction_sha256'])
                trials=[evaluate(d,r['p'],groups[rep],rep)[:2] for rep in range(1,4)]
                shortlist.append(dict(round=r['round'],index=r['index'],p=r['p'],
                                      original=r['loss'],validation=trials,
                                      mean=float(np.mean([t[0] for t in trials]))))
                if len(shortlist)==16: break
            choice=min(shortlist,key=lambda a:a['mean'])
            p=choice['p']; a=design(d,p); coeff=[]
            for j in range(2):
                pair=pair_design(d,p,j)
                coeff.extend(fit(d,p,a,d['dev'],j,pair,np.ones(len(pair[0]),bool)))
            atomic(frozen_path,dict(choice=choice,confirmation=shortlist,prices=coeff,
                unique_predictions=len({r['prediction_sha256'] for r in rows}),configurations=unique,
                actual_fold_fits=len(rows)*3*2+len(shortlist)*3*3*2,full_fits=2,
                runtime=dict(python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__),
                source_input_digest=private.name,trial_log_sha256=digest(private/'trials.jsonl')))
        frozen=json.loads(frozen_path.read_text())
        assert frozen['trial_log_sha256']==digest(private/'trials.jsonl')
        report(d,frozen,args,private)
        print('동결후 재현 완료',private/'result.json',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('exe',type=lambda s:Path(s).resolve())
    parser.add_argument('cache',type=lambda s:Path(s).resolve())
    parser.add_argument('--rounds',type=int,default=ROUNDS)
    run(parser.parse_args())
