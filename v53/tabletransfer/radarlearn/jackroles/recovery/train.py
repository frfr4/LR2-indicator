"""같은 훈련 원곡 경계에서 실제 재입력 잔류량의 비음수 가격을 적합하고 동결한다."""
import argparse
import csv
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import fcntl
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('original_role_training',HERE.parent/'model/train.py')
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
MODES=('recent','memory')
REG=(.03,.30,3.0)


def write(path,d):
    tmp=path.with_suffix(path.suffix+'.partial');tmp.write_text(json.dumps(d,indent=2,allow_nan=False)+'\n');tmp.replace(path)


def physical(path,keys):
    ix={md:i for i,md in enumerate(keys)}
    x=np.full((3,len(keys),2,3,3),np.nan)
    names=[f'{m}_{r}_{t}' for m in MODES for r in ('short','chord','anchor') for t in (75,180,450)]
    with path.open() as f:
        for r in csv.DictReader(f,delimiter='\t'):
            k=ix[r['md5']];v=(.98,1.,1.02).index(float(r['rate']))
            if np.isfinite(x[v,k,0,0,0]):raise ValueError('중복 특징')
            x[v,k]=np.array([float(r[n]) for n in names]).reshape(2,3,3)
    assert np.isfinite(x).all() and np.all(x[1:]>=x[:-1])
    return x


def fit(panel,x,base,ridge):
    result=[];gradients=[]
    for j,target in enumerate(old.TARGETS):
        diff0,w=panel.samples(j,base[:,target]/100.)
        if not len(w):raise ValueError('role group has no eligible pairs')
        scale=np.sqrt(np.mean(x[panel.ix,j]**2,axis=0));scale[scale==0]=1.
        dp=np.stack([panel.samples(j,x[:,j,t])[0]/scale[t] for t in range(3)],axis=1)
        def objective(p):
            margin=diff0+dp@p
            return float(w@np.logaddexp(0,-margin)+ridge*(p@p)), -(w*expit(-margin))@dp+2*ridge*p
        sol=minimize(objective,np.zeros(3),jac=True,method='L-BFGS-B',bounds=[(0,None)]*3,
                     options={'ftol':1.e-14,'gtol':1.e-11,'maxiter':500})
        if not sol.success:raise ValueError(sol.message)
        _,g=objective(sol.x)
        kkt=np.where(sol.x>1.e-9,abs(g),np.maximum(0.,-g))
        if np.max(kkt)>2.e-6:raise ValueError('nonnegative price optimality mismatch')
        result.append((100*sol.x/scale).tolist())
        gradients.append(objective(np.zeros(3))[1].tolist())
    return result,gradients


def apply(base,x,coefficients):
    out=base.copy();out[:,old.TARGETS]+=np.einsum('nrt,rt->nr',x,coefficients)
    return out


def train(private):
    dest=private/'jackroles-recovery-20261204'
    lock=(dest/'training.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    keys,family,context,tags,ti,si,_,base,inputs=old.data(private)
    path=dest/'features.tsv';extract=json.loads((dest/'features.json').read_text())
    assert old.legacy.sha(path)==extract['sha256']
    files={'training':old.legacy.sha(Path(__file__)),'v2-fixed-features':old.legacy.sha(private/'jackroles-20261204/v2/features.tsv'),
           'motion':extract,'input':inputs,'protocol':old.legacy.sha(HERE/'protocol.md')}
    ident=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
    folder=dest/'checkpoints'/ident;folder.mkdir(parents=True,exist_ok=True)
    x=physical(path,keys);folds=np.array([old.hash_fold(family[k]) for k in ti])
    def panel(i):return old.Panel(i,family,context,base,tags)
    tr=panel(ti);se=panel(si)
    folds_train=[panel(ti[folds!=k]) for k in range(4)]
    folds_held=[panel(ti[folds==k]) for k in range(4)]
    oof=panel(ti);oof.pairs=[np.concatenate([d.pairs[j] for d in folds_held]) for j in range(3)]
    reference={'oof':oof.report(base),'select':se.report(base)}
    trials=[]
    for m,name in enumerate(MODES):
        features=x[1,:,m]
        for rid,ridge in enumerate(REG):
            cp=folder/f'{name}-{rid}.json'
            if cp.is_file():trials.append(json.loads(cp.read_text()));continue
            cv=[];pred=base.copy()
            for j,sub in enumerate(folds_train):
                p,_=fit(sub,features,base,ridge);cv.append(p)
                pi=ti[folds==j];pred[pi]=apply(base[pi],features[pi],p)
            full,grad=fit(tr,features,base,ridge)
            trial=dict(mode=name,ridge=ridge,oof=oof.report(pred),select=se.report(apply(base,features,full)),
                       full=full,gradient_zero=grad,folds=cv,axis_optimizations=15)
            write(cp,trial);trials.append(trial)
    chosen={name:min((r for r in trials if r['mode']==name),key=lambda r:(r['oof']['macro'],-r['ridge'])) for name in MODES}
    frozen=chosen['memory'];p=np.array(frozen['full']);pred=apply(base,x[1,:,1],p)
    gates={}
    for phase in ('oof','select'):
        a,s,c=frozen[phase],reference[phase],chosen['recent'][phase]
        gates[phase]=dict(beats_S=a['macro']<s['macro']-1.e-12,beats_recent=a['macro']<c['macro']-1.e-12,
                          roles_nonworse=all(a[k]['loss']<=s[k]['loss']+1.e-12 for k in old.ROLES),
                          specialist_retained=a['specialist_top2']>=s['specialist_top2']-1.e-12)
    bare=np.zeros_like(base)
    bare_coef,bare_grad=fit(tr,x[1,:,1],bare,.30)
    diagnose=apply(bare,x[1,:,1],bare_coef)
    change=pred[:,old.TARGETS]-base[:,old.TARGETS]
    native_receipt=dest/'predictions.tsv'
    prediction_rows=[dict(md5=md,**dict(zip(old.AXES,map(lambda y:format(float(y),'.17g'),r)))) for md,r in zip(keys,pred,strict=True)]
    old.legacy.table(native_receipt,['md5',*old.AXES],prediction_rows)
    receipt=dict(spec_sha256=files['protocol'],input_sha256=ident,feature_sha256=files['motion']['sha256'],predictions=old.legacy.sha(native_receipt),
                 training_charts=len(ti),training_families=len(set(family[ti])),select_charts=len(si),select_families=len(set(family[si])),
                 settings=len(trials),axis_fits=sum(t['axis_optimizations'] for t in trials),diagnostic_axis_fits=3,
                 distinct_full_vectors=len({json.dumps(t['full']) for t in trials}),features=list(old.ROLES),tau_ms=[75,180,450],
                 selected=chosen,baseline=reference,gates=gates,development_pass=all(all(r.values()) for r in gates.values()),
                 no_S_diagnostic=dict(coefficients=bare_coef,gradient=bare_grad,select=se.report(diagnose),train=tr.report(diagnose)),
                 changed_cells_by_role=(np.abs(change)>1.e-8).sum(axis=0).tolist(),maximum_change_by_role=change.max(axis=0).tolist())
    target=dest/'frozen.json'
    if target.exists() and json.loads(target.read_text())!=receipt:raise ValueError('이전 동결 실행과 다름')
    write(target,receipt);write(dest/'inputs.json',files)
    for phase in ('oof','select'):print(phase,reference[phase]['macro'],chosen['recent'][phase]['macro'],frozen[phase]['macro'])
    print('selected',frozen['ridge'],frozen['full'],'diagnostic',bare_coef,'pass',receipt['development_pass'],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('private',type=Path)
    os.umask(0o077);train(parser.parse_args().private.resolve())
