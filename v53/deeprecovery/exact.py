"""모든 물리 가설을 세 원곡군 분할에서 S 정밀 모델로 직접 적합한다."""
import argparse
from dataclasses import replace
import fcntl
import hashlib
import itertools
import json
import os
from pathlib import Path
import numpy as np

from campaign import digest, source_inputs
from movement_inputs import (HERE,V53,MODEL,FIELDS,common,data,design,base_fold,
                     easy_part,features,infer,learn,save_npz,stats)


POWERS={'shallow':(0,), 'original':(1,), 'steep':(2,), 'all':(0,1,2)}
PRICE_GROUPS={'mean':(0,), 'devices':(1,2), 'worst_layouts':(3,4), 'layout_range':(1,2,3,4,5,6)}
REGIMES={'S':(.028,.75), 'ridge':(.052,.75), 'less_proxy':(.028,.35)}
NAMES=[*FIELDS,'low_1_3_mae','high_25_28_mae','high_25_28_strict']


def grid():
    for powers,group,ending,regime in itertools.product(POWERS,PRICE_GROUPS,('off','on'),REGIMES):
        if (powers,group,ending,regime)==('original','mean','off','S'): continue
        action=np.zeros((3,8))
        if ending=='on':
            # Per-device temporal order versus uniform error placement.
            action[list(POWERS[powers]),2:4]=.15/np.sqrt(2*len(POWERS[powers]))
        price=np.zeros((3,7))
        cols=PRICE_GROUPS[group]
        price[np.ix_(POWERS[powers],cols)]=1./np.sqrt(len(cols)*len(POWERS[powers]))
        ridge,aux=REGIMES[regime]
        name='_'.join((powers,group,ending,regime))
        yield name,{'powers':powers,'cost_group':group,'ending':ending,'regime':regime,'ridge':ridge,'aux':aux,
                    'action':action.ravel().tolist(),'price':price.ravel().tolist()}


def exact_fit(d,features,w,prices,q,tr,te,aux,old,oldpart):
    f=np.c_[d['F'][0],prices*np.array(q['price'])]
    weight=np.r_[w,q['action']]
    spec=replace(MODEL,ridge=q['ridge'],aux=q['aux'])
    model=learn(features,weight,f,0,spec,d['pop'],d['Y'][:,0],tr,d['m'],aux,d['Y'][:,1])
    val=old.copy()
    val[:,0]+=.8*(easy_part(infer(features[te],f[te],model,spec),d['m'])-oldpart)
    val[d['L'][te,34]<50,0]=-1.
    return val,model


def metrics(yy,pred):
    low=(yy[:,0]>=1)&(yy[:,0]<4)
    high=(yy[:,0]>=25)&(yy[:,0]<=28)
    y=yy[:,0];delta=np.abs(np.rint(pred[:,0]*100)-np.rint(y*100))
    return np.r_[stats(pred,yy),delta[low].mean()/100,delta[high].mean()/100,(delta[high]<20).sum()]


def main(root):
    primary=json.loads((root/'model.json').read_text())
    cache=root/primary['screen_sha256']
    exposure=root/'exposure.tsv'
    assert digest(source_inputs(exposure))==primary['screen_sha256']
    stage=root/'exact'
    stamp=digest([HERE/'exact.py',HERE/'campaign.py',cache/primary['selection_sha256']/'frozen.json'])
    work=stage/stamp
    work.mkdir(parents=True,exist_ok=True)
    d=data()
    neutral,price=features(d,exposure)
    z,w=design(d,0,MODEL)
    x=np.column_stack((z,neutral))
    configs=dict(grid())
    assert len(configs)==95
    common.dump(work/'protocol.json',{'models':list(configs),'folds_per_split':5,'splits':[0,1,2],
        'count':len(configs),'controls':['S','S_recovery'],'win_all':['loss','easy_mae','gap_mae','strict','p90',
        'low_1_3_mae','high_25_28_mae','high_25_28_strict'],'required_win_splits':2,
        'fallback':'minimum development loss','earlier_candidate':primary['candidate'],'input':primary['screen_sha256']})
    blocks={}
    for r,k in itertools.product(range(3),range(5)):
        tr,te,path,old,part=base_fold(d,r,k,cache)
        with np.load(path) as a: aux=a['easy']
        blocks[r,k]=(tr,te,aux,old,part)
    scores={}
    prev=cache/primary['selection_sha256']
    for name,q in {'S':None,'S_recovery':None,**configs}.items():
        measurements=[]
        for r in range(3):
            pred=np.full_like(d['Y'],np.nan)
            for k in range(5):
                tr,te,aux,old,part=blocks[r,k]
                if q is None:
                    check=prev/f'cv_{name}_{r}_{k}.npz'
                else:
                    check=work/f'cv_{name}_{r}_{k}.npz'
                    if not check.exists():
                        v,_=exact_fit(d,x,w,price,q,tr,te,aux,old,part)
                        save_npz(check,values=v)
                with np.load(check) as f: pred[te]=f['values']
            assert np.isfinite(pred[d['dev']]).all() and np.isnan(pred[~d['dev']]).all()
            measurements.append(metrics(d['Y'][d['dev']],pred[d['dev']]))
        scores[name]=np.array(measurements)
        if len(scores)%8==0: print('exact',len(scores)-2,'/',len(configs),flush=True)
    common.OUT=work
    common.save('exact_cv.tsv',['candidate','split',*NAMES],[[name,i,*row] for name,m in scores.items() for i,row in enumerate(m)])
    base=scores['S']
    def passing(name):
        a=scores[name]
        r=base.mean(axis=0);v=a.mean(axis=0)
        lower=[0,1,2,4,7,8]; higher=[3,9]
        return (v[lower]<=r[lower]).all() and (v[higher]>=r[higher]).all() and (a[:,0]<base[:,0]).sum()>=2
    passed=[name for name in configs if passing(name)]
    winner=min(passed or list(configs),key=lambda name:scores[name][:,0].mean())
    q=configs[winner]
    result={'stage':'exact','candidate':winner,'params':q,'passed':passed,'dev_pass':bool(passed),
            'settings':len(configs),'refits':len(configs)*15,'selection_sha256':stamp,
            'screen_sha256':primary['screen_sha256'],'fields':NAMES,'scores':scores[winner].mean(0).tolist(),
            'frozen_before_external':True}
    common.dump(work/'frozen.json',result)
    tr,te,path,old,part=base_fold(d,0,-1,cache)
    with np.load(path) as a:
        pred,model=exact_fit(d,x,w,price,q,tr,te,a['easy'],old,part)
    model_path=work/'weights.npz'
    save_npz(model_path,**dict(zip(('mean','scale','centers','alpha','price'),model)))
    path=stage/'predictions.tsv'
    rows=['md5\tcandidate_easy\tcandidate_hard',*[f'{key}\t{e:.16g}\t{h:.16g}' for key,(e,h) in zip(d['md'],pred)]]
    common.atomic(path,('\n'.join(rows)+'\n').encode())
    result.update(weights_file=str(model_path.relative_to(stage)),weights_sha256=hashlib.sha256(model_path.read_bytes()).hexdigest(),
                  predictions_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    common.dump(stage/'model.json',result)
    print('exact frozen',winner,result['dev_pass'],result['weights_sha256'],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    args=parser.parse_args()
    root=args.root.resolve()
    if root.is_relative_to(V53.parent): raise ValueError('비공개 폴더가 필요합니다')
    with (root/'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        main(root)
