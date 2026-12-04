"""교대 짤연타의 TECH 연구 후보를 원곡별로 적합한다."""
import argparse
import csv
from collections import Counter, defaultdict
import hashlib
import itertools
import json
import os
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

from measure import sha, table

HERE=Path(__file__).resolve().parent
AXES=('NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOF-LAN')
COLS=['axis_'+k.lower().replace('-','') for k in AXES]
COSTS=['full_l4','projected_only_l4','continued_l4','parallel_l4']


def save(path,value):
    temp=path.with_suffix('.partial')
    temp.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    temp.replace(path)


def family_weights(labels):
    frequencies=Counter(labels)
    w=np.array([1./frequencies[f] for f in labels])
    return w/w.sum()


def fit(x,y,families,contrasts,synthetic_level,strength,ridge):
    w=family_weights(families)
    scale=np.sqrt(w@np.square(x));scale[scale==0]=1.
    a=x/scale
    if not np.isfinite(synthetic_level) or synthetic_level<=0:raise ValueError("합성 학습군의 TECH 눈금이 비어 있습니다")
    d=contrasts/scale*(scale[0]/synthetic_level)
    target=y/scale[0]
    prior=np.zeros(len(scale));prior[0]=1.
    def loss(theta):
        drift=a@theta-target
        gap=d@theta
        offset=theta-prior
        value=w@np.square(drift)+strength*np.logaddexp(0.,-gap).mean()+ridge*(offset@offset)
        grad=2*a.T@(w*drift)-strength*d.T@expit(-gap)/len(gap)+2*ridge*offset
        return value,grad
    res=minimize(loss,prior,method='L-BFGS-B',jac=True,bounds=[(0.,None)]*len(scale),
                 options=dict(maxiter=600,maxls=60,ftol=1e-13,gtol=2e-8))
    if not res.success:
        res=minimize(loss,res.x,method='SLSQP',jac=True,bounds=[(0.,None)]*len(scale),
                     options=dict(maxiter=600,ftol=1e-12))
    gradient=loss(res.x)[1]
    projected=np.where(res.x>1e-8,gradient,np.minimum(gradient,0.))
    if not res.success or np.max(abs(projected))>1e-5:
        raise ValueError((res.message,projected))
    return res.x*scale[0]/scale


def roots(data):
    ext={r['family'] for r in table(data/'external/charts.tsv')}
    old=table(data/'external/old-crosswalk.tsv')
    roles=defaultdict(set)
    for r in old:roles[r['family']].add(r['old_role'])
    return {r['md5']:(r['family'],r['old_role']) for r in old
            if len(roles[r['family']])==1 and r['family'] not in ext}


def run(private):
    base=private/'radarlearn-20261204/data'
    dst=private/'jackruns-20261204/alternation'
    core=private/'tabletransfer/native.tsv'
    outside=base/'external/native.tsv'
    lab=base/'select/labels.tsv'
    tracked=[Path(__file__),HERE/'protocol.md',dst/'features.tsv',dst/'contrasts.tsv',core,outside,lab,
             base/'train/hard.tsv',base/'select/hard.tsv',base/'external/old-crosswalk.tsv',base/'external/charts.tsv']
    hashes={str(p.relative_to(private)) if private in p.parents else p.name:sha(p) for p in tracked}
    identity=hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
    folder=dst/'fits'/identity;folder.mkdir(parents=True,exist_ok=True)
    roots_and_roles=roots(base)
    rows=table(core);n=len(rows);rows+=table(outside)
    index={r['md5']:i for i,r in enumerate(rows)}
    feat={r['md5']:r for r in table(dst/'features.tsv')}
    assert len(index)==len(feat)==7188 and n==6420
    family=np.array([roots_and_roles.get(r['md5'],('',''))[0] for r in rows])
    roles=np.array([roots_and_roles.get(r['md5'],('',''))[1] for r in rows])
    train=np.flatnonzero(roles=='train');sel=np.flatnonzero(roles=='select')
    assert (len(train),len(sel))==(2067,458) and set(family[train]).isdisjoint(family[sel])
    fold=np.array([int(hashlib.sha256(f.encode()).hexdigest(),16)%3 for f in family])
    base_scores=np.array([[float(row[k]) for k in COLS] for row in rows])
    x=np.array([[float(r[COLS[1]]),*[float(feat[r['md5']][k]) for k in COSTS]] for r in rows])
    synthetic=table(dst/'contrasts.tsv')
    ctrl=np.array([[float(r['tech']),*[float(r[k]) for k in COSTS]] for r in synthetic])
    assert all((a['pattern'],b['pattern'])==('short','long') and
               all(a[c]==b[c] for c in ('family','form','hz','flip')) for a,b in zip(synthetic[::2],synthetic[1::2]))
    dx=ctrl[::2]-ctrl[1::2]
    code=np.array([int(r['family']) for r in synthetic[::2]])
    synthtrain=code%4!=0; synthsel=~synthtrain
    source_top=base_scores.max(axis=1)
    def public(role):
        rows=table(base/role/'hard.tsv')
        return [(index[r['md5']],float(r['hard'])) for r in rows if roles[index[r['md5']]]==role and 3<=float(r['hard'])<=26]
    ht,lt=np.array(public('train')).T; hs,ls=np.array(public('select')).T
    ht=ht.astype(int);hs=hs.astype(int)
    w=family_weights(family[ht])
    hmat=np.column_stack([np.ones(len(ht)),lt])
    intercept,slope=np.linalg.lstsq(hmat*w[:,None]**.5,source_top[ht]*w**.5,rcond=None)[0]
    targets=intercept+slope*ls
    selected_labels=sorted({(index[r['md5']],AXES.index(r['axis'])) for r in table(lab)
                            if r['axis'] in AXES and r['evidence']=='positive' and roles[index[r['md5']]]=='select'})
    li,la=np.array(selected_labels).T
    def metrics(values):
        scores=base_scores[li].copy();scores[:,1]=values[li]
        good=int(np.sum((scores>scores[np.arange(len(la)),la,None]).sum(axis=1)<=1))
        peaks=base_scores[hs].copy();peaks[:,1]=values[hs]
        return good,float(np.average(abs(peaks.max(axis=1)-targets),weights=family_weights(family[hs])))
    keep,peak0=metrics(x[:,0])
    experiments=[]
    for i,(width,strength,ridge) in enumerate(itertools.product((2,3,5),(.03,.1,.3,1.),(.001,.01,.1))):
        checkpoint=folder/f'{i:03}.json'
        if checkpoint.is_file():experiments.append(json.loads(checkpoint.read_text()));continue
        oof=0;tested=0
        beta_folds=[]
        for k in range(3):
            tr=train[fold[train]!=k]
            syn_fit=synthtrain & (code%3!=k);syn_test=synthtrain & (code%3==k)
            scale=np.sqrt(np.mean(np.square(ctrl[:,0][np.repeat(syn_fit,2)])))
            beta=fit(x[tr,:width],x[tr,0],family[tr],dx[syn_fit,:width],scale,strength,ridge)
            beta_folds.append(beta.tolist());oof+=int(np.sum(dx[syn_test,:width]@beta>1e-9));tested+=int(syn_test.sum())
        scale=np.sqrt(np.mean(np.square(ctrl[:,0][np.repeat(synthtrain,2)])))
        beta=fit(x[train,:width],x[train,0],family[train],dx[synthtrain,:width],scale,strength,ridge)
        estimate=x[:,:width]@beta;retained,peak=metrics(estimate)
        row=dict(number=i,features=(['S_TECH']+COSTS)[:width],strength=strength,ridge=ridge,
                 fold_coefficients=beta_folds,coefficients=beta.tolist(),oof_pairs=tested,oof_hits=oof,
                 select_pairs=int(synthsel.sum()),select_hits=int(np.sum(dx[synthsel,:width]@beta>1e-9)),
                 positive_top2=retained,peak_mae=peak,passed=retained>=keep and peak<=peak0+1e-12,
                 drift=float(np.average(abs(estimate[sel]-x[sel,0]),weights=family_weights(family[sel]))))
        save(checkpoint,row);experiments.append(row)
    def ordering(r):
        return (max(0,keep-r['positive_top2']),max(0,r['peak_mae']-peak0-1e-12),-r['select_hits'],-r['oof_hits'],r['drift'],r['number'])
    winner=min(experiments,key=ordering)
    beta=winner['coefficients']
    predictions=base_scores.copy();predictions[:,1]=x[:,:len(beta)]@beta
    assert np.isfinite(predictions).all() and (predictions>=0).all()
    for lo,hi,name in ((0,n,'predictions.tsv'),(n,len(rows),'external-predictions.tsv')):
        with (dst/name).open('w') as f:
            print('md5',*AXES,sep='\t',file=f)
            for i in range(lo,hi):print(rows[i]['md5'],*(format(s,'.17g') for s in predictions[i]),sep='\t',file=f)
    manifest=dict(identity=identity,inputs=hashes,settings=len(experiments),fits=4*len(experiments),
                  distinct_final_fits=len({tuple(r['coefficients']) for r in experiments}),strict_train=len(train),strict_select=len(sel),
                  select_positive_total=len(la),S_select_positive_top2=keep,select_hard=len(hs),S_peak_mae=peak0,
                  S_select_hits=int(np.sum(dx[synthsel,0]>1e-9)),select_pairs=int(synthsel.sum()),
                  S_dev_hits=int(np.sum(dx[synthtrain,0]>1e-9)),dev_pairs=int(synthtrain.sum()),gates=sum(r['passed'] for r in experiments),
                  selected=winner,predictions_sha256=sha(dst/'predictions.tsv'),external_sha256=sha(dst/'external-predictions.tsv'))
    save(dst/'frozen.json',manifest)
    with (dst/'attempts.tsv').open('w') as out:
        keys=[k for k in winner if k not in ('fold_coefficients',)]
        writer=csv.writer(out,delimiter='\t',lineterminator='\n');writer.writerow(keys)
        for r in experiments:writer.writerow([json.dumps(r[k],ensure_ascii=False,separators=(',',':')) if isinstance(r[k],list) else r[k] for k in keys])
    print(json.dumps({k:v for k,v in manifest.items() if k!='inputs'},ensure_ascii=False))

if __name__=='__main__':
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path)
    run(p.parse_args().private.resolve())
