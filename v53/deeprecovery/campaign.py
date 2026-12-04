"""상태/로그는 개인 작업 폴더에 보관하고 개발에서 선정된 모델만 내보낸다."""
import argparse
from dataclasses import replace
import fcntl
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import scipy
from movement_inputs import (HERE,V53,FIELDS,MODEL,base_fold,common,data,design,easy_part,features,
                  full_design,infer,learn,save_npz,stats)
from screen import search,WIDTH,ROUNDS


def digest(paths):
    h=hashlib.sha256()
    for path in paths:
        h.update(path.name.encode())
        with path.open('rb') as f:
            for chunk in iter(lambda:f.read(1<<20),b''): h.update(chunk)
    h.update(f'{np.__version__}/{scipy.__version__}'.encode())
    return h.hexdigest()


def source_inputs(path):
    return [path,HERE/'movement_inputs.py',HERE/'screen.py',HERE/'exposure.cpp',V53/'endingstudy/ending.hpp',
            *[Path(n) for n in ('s_inputs.npz','observations.zip','entries.json','native_s.tsv')],
            *[Path(f's_aux_{i}.npz') for i in range(-1,5)],
            *[V53/p for p in ('endingstudy/recovery_cv.py','endingstudy/study.py','rounds/common.py',
                'fingering/fit_s.py','fingering/search.py','fingering/training.py','fingering/players_fit.py',
                'balance/fit_r.py','tempo/fit_gauge.py')]]


def trial(d,neutral,costs,q,name,rep,k,root,output=None):
    tr,te,path,old,oldpart=base_fold(d,rep,k,root)
    if name=='S': return te,old
    if name=='S_recovery':
        z,w=design(d,0,MODEL)
        f=np.c_[d['F'][0],costs[:,7]]
        spec=MODEL
    elif name=='default_TOTAL':
        z,w,f,spec=full_design(d,neutral,costs,q)
        f=f[:,:3]
    elif name=='uniform_default':
        # Keep only the two per-device uniform capacities for each gradient.
        flat=neutral.copy()
        for j in range(3): flat[:,8*j+2:8*(j+1)]=0.
        z,w,f,spec=full_design(d,flat,costs,q)
        f=f[:,:3]
    else:
        z,w,f,spec=full_design(d,neutral,costs,q)
    with np.load(path) as a:
        model=learn(z,w,f,0,spec,d['pop'],d['Y'][:,0],tr,d['m'],a['easy'],d['Y'][:,1])
    val=old.copy()
    val[:,0]+=.8*(easy_part(infer(z[te],f[te],model,spec),d['m'])-oldpart)
    blocked=d['L'][te,34]<50
    val[blocked,0]=-1.
    if output is not None:
        save_npz(output,**dict(zip(('mean','scale','centers','alpha','price'),model)))
    return te,val


def run(root,exposure,screen_only=False):
    d=data()
    neutral,costs=features(d,exposure)
    stamp=digest(source_inputs(exposure))
    cache=root/stamp
    cache.mkdir(parents=True,exist_ok=True)
    elite,history=search(d,neutral,costs,cache)
    if screen_only: return
    final_tag=digest([HERE/'campaign.py'])
    final=cache/final_tag
    final.mkdir(exist_ok=True)
    common.OUT=final
    common.save('screen.tsv.gz',['round','trial','action_2','action_4','action_6','price_2','price_4',
        'price_6','ridge','aux',*FIELDS],
        [[a['round'],a['trial'],*a['params']['action'],*a['params']['price'],
          a['params']['ridge'],a['params']['aux'],*a['scores']] for a in history])
    # Confirm eight low-loss but distinct configurations. Elite descendants
    # can be numerically close, so reserve four slots for separate search sectors.
    ordered=sorted(history,key=lambda x:(x['scores'][0],x['round'],x['trial']))
    chosen=ordered[:4]
    def sector(q): return (int(np.argmax(q['action'])),int(np.argmax(q['price'])),q['ridge']>=.03)
    seen={sector(a['params']) for a in chosen}
    for a in ordered:
        group=sector(a['params'])
        if group in seen: continue
        chosen.append(a);seen.add(group)
        if len(chosen)==8: break
    assert len(chosen)==8
    names={f"r{a['round']}_{a['trial']}":a['params'] for a in chosen}
    cases={'S':{},'S_recovery':{},**names}
    result={}
    def confirm(name,q):
        vals=[]
        for rep in (0,1,2):
            pred=np.full_like(d['Y'],np.nan)
            for k in range(5):
                file=final/f'cv_{name}_{rep}_{k}.npz'
                g=common.folds(d,rep)
                test=d['dev']&(g==k)
                if not file.exists():
                    te,v=trial(d,neutral,costs,q,name,rep,k,cache)
                    assert np.array_equal(te,test)
                    save_npz(file,values=v)
                with np.load(file) as p: pred[test]=p['values']
            vals.append(stats(pred[d['dev']],d['Y'][d['dev']]))
        result[name]=np.array(vals)
        print('confirm',name,np.mean(vals,axis=0)[:4],flush=True)
    for name,q in cases.items(): confirm(name,q)
    ref=result['S']
    def eligible(name):
        val=result[name]
        m=val.mean(0);r=ref.mean(0)
        return (m[:3]<=r[:3]).all() and m[3]>=r[3] and (val[:,0]<ref[:,0]).sum()>=2
    passed=[name for name in names if eligible(name)]
    winner=min(passed or list(names),key=lambda n:result[n][:,0].mean())
    q=names[winner]
    # Equal architecture with all actual/default hand recovery costs removed.
    confirm('default_TOTAL',q)
    confirm('uniform_default',q)
    common.save('confirm.tsv',['model','split',*FIELDS],[[n,r,*row] for n,rs in result.items() for r,row in enumerate(rs)])
    decision={'candidate':winner,'params':q,'dev_pass':bool(passed),'passed':passed,'scores':result[winner].mean(0).tolist(),
        'fields':FIELDS,'screen_sha256':stamp,'selection_sha256':final_tag,'rounds':ROUNDS,'width':WIDTH,
        'settings':len(history),'finalists':len(names),'frozen_before_external':True,
        'controls':['S','S_recovery','default_TOTAL','uniform_default'], 'common_loss':'easy_mae + 0.5*gap_mae + 0.2*easy_p90 + 0.2*(1-strict_rate)'}
    common.dump(final/'frozen.json',decision)
    model_file=final/'weights.npz'
    te,pred=trial(d,neutral,costs,q,winner,0,-1,cache,model_file)
    assert te.all() and np.isfinite(pred).all()
    rows=['md5\tcandidate_easy\tcandidate_hard',*[f'{key}\t{e:.16g}\t{h:.16g}' for key,(e,h) in zip(d['md'],pred)]]
    common.atomic(root/'predictions.tsv',('\n'.join(rows)+'\n').encode())
    decision.update({'weights_sha256':hashlib.sha256(model_file.read_bytes()).hexdigest(),
         'predictions_sha256':hashlib.sha256((root/'predictions.tsv').read_bytes()).hexdigest(),
         'weights_file':str(model_file.relative_to(root))})
    common.dump(root/'model.json',decision)
    print('frozen',winner,decision['weights_sha256'],flush=True)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('private_root',type=Path)
    cli.add_argument('--screen-only',action='store_true')
    args=cli.parse_args()
    root=args.private_root.resolve()
    if root.is_relative_to(V53.parent): raise ValueError('비공개 폴더가 필요합니다')
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (root/'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        run(root,root/'exposure.tsv',args.screen_only)

if __name__=='__main__':
    main()
