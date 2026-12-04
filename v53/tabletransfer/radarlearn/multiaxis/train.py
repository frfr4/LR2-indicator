"""내부 원곡 OOF → 허용 선발 → 재적합 및 동결. 확인군 자료는 읽지 않는다."""
import argparse
import csv
import fcntl
import hashlib
import json
import os
from pathlib import Path
import time

import numpy as np

from data import AXES, HERE, hashes, load, sha, write
from model import config,estimate,metric,predict


def main(private,limit):
    dir=private/'radarlearn-20261204/multiaxis'
    digests=hashes(private)
    key=hashlib.sha256(json.dumps(digests,sort_keys=True).encode()).hexdigest()
    checkpoints=dir/'fits'/key
    checkpoints.mkdir(parents=True,exist_ok=True)
    d=load(private,['train'])
    tr=d['role']=='train'
    assert not set(d['family'][tr])&set(d['family'][~tr])
    by_fold=[]
    for f in range(3):
        va=tr&(d['fold']==f); train=tr&~va
        assert not set(d['family'][va])&set(d['family'][train])
        by_fold.append((train,va))
    started=time.time(); done=0
    for i in range(limit):
        ck=checkpoints/(f'{i:04d}.json')
        if ck.exists():continue
        p=config(i)
        scores=[]; models=[]; oof=np.zeros((len(tr),5))
        for fits,valid in by_fold:
            model=estimate(d,fits,p)
            z=predict(d,model)
            loss,parts=metric(d,valid,model,z)
            scores.append([loss,parts]);models.append(model);oof[valid]=z[valid,:5]
        fp=hashlib.sha256(np.ascontiguousarray(oof[tr]).tobytes()).hexdigest()
        write(ck,dict(i=i,params=p,loss=float(np.mean([x[0] for x in scores])),
                      oof=scores,fp=fp,fold_models=models))
        done+=1
        if done==1 or done%32==0: print('설정',i+1,'누적 개별 5축 적합',(i+1)*15,'초',round(time.time()-started,1),flush=True)
    if limit!=512: return
    hist=[json.loads((checkpoints/f'{i:04d}.json').read_bytes()) for i in range(512)]
    unique=len({v['fp'] for v in hist})
    if unique!=512:raise ValueError(('중복 OOF',unique))
    shortlist=sorted(hist,key=lambda v:(v['loss'],v['i']))[:12]
    d=load(private,['train','select'])
    sel=d['role']=='select'
    assert set(d['family'][sel]).isdisjoint(d['family'][tr])
    scored=[]
    for row in shortlist:
        model=estimate(d,tr,row['params'])
        loss,parts=metric(d,sel,model,predict(d,model))
        scored.append(dict(i=row['i'],value=loss,parts=parts,params=row['params'],oof=row['loss']))
    best=min(scored,key=lambda r:(r['value'],r['i']))
    final=estimate(d,tr|sel,best['params'])
    out=dict(run_digest=key,input_sha256=digests,choice=best,shortlist=scored,model=final,
             axes=list(AXES),trained_axes=list(AXES[:5]),configs=512,unique_train_oof=unique,
             fold_axis_fits=512*3*5,select_axis_fits=12*5,final_axis_fits=5,
             development='train+select',weights='physical features powered, then positive independent prices')
    write(dir/'frozen.json',out)
    z=predict(d,final)
    tmp=dir/'predictions.partial'
    with tmp.open('w') as f:
        w=csv.writer(f,delimiter='\t',lineterminator='\n')
        w.writerow(['md5',*AXES])
        for k,values in zip(d['md'],z):w.writerow([k,*[f'{v:.17g}' for v in values]])
    tmp.replace(dir/'predictions.tsv')
    print('동결',key,sha(dir/'frozen.json'),sha(dir/'predictions.tsv'),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path)
    p.add_argument('--limit',type=int,default=512)
    args=p.parse_args()
    with (args.private/'radarlearn-20261204/multiaxis/train.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        main(args.private.resolve(),args.limit)
