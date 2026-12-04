"""정배치 재타 속도·주변 레인 교체에 대한 전곡 외부 표식의 원곡 분리 적합."""
import argparse
import hashlib
import json
import os
from collections import Counter
from pathlib import Path

for name in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","OMP_NUM_THREADS"):os.environ[name]="1"
import numpy as np
from scipy.special import expit

from panel import HERE,panel,table
MINI="https://lets-go-time-hell.github.io/mini-jack/"
STREAM="https://lets-go-time-hell.github.io/code-stream-table/"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def once(path,report):
    b=(json.dumps(report,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+"\n").encode()
    if path.is_file():
        if path.read_bytes()!=b:raise ValueError("기존 확정 자료와 다름 "+path.name)
    else:
        tmp=path.with_suffix(path.suffix+".tmp");tmp.write_bytes(b);tmp.replace(path)


def fold(k):
    return int(hashlib.sha256(("grip-context-v1/"+k).encode()).hexdigest()[:16],16)%4


def marked(data,source):
    if source=="specialist":
        tags=data["positive"]
        return ("JACK",MINI) in tags,("NOTES",STREAM) in tags
    tags=data["comment"]
    return ("short_explicit","getaji") in tags,("simultaneous_unsized","getaji") in tags


def equal(f):
    _,inv,cnt=np.unique(f,return_inverse=True,return_counts=True)
    return 1/(cnt[inv]*len(cnt))


def fit(x,y,f):
    w=equal(f);average=w@x;sd=np.sqrt(w@(x-average)**2)
    scale=np.where(sd>0,sd,1.)
    z=np.column_stack((np.ones(len(x)),(x-average)/scale))
    freq=float(w@y);assert 0<freq<1
    b=np.zeros(z.shape[1]);b[0]=np.log(freq/(1-freq))
    ridge=np.diag([0.]+[.1]*x.shape[1])
    for it in range(50):
        p=expit(z@b)
        grad=z.T@(w*(p-y))+ridge@b
        if abs(grad).max()<1.e-11:break
        h=z.T@((w*p*(1-p))[:,None]*z)+ridge
        b-=np.linalg.solve(h,grad)
    else:raise ValueError("고정 볼록 목적 수렴 실패")
    return dict(center=average.tolist(),scale=scale.tolist(),coefficient=b.tolist(),iterations=it)


def logits(fit_,x):
    b=np.array(fit_["coefficient"])
    return b[0]+(x-fit_["center"])/fit_["scale"]@b[1:]


def area(y,z,w):
    pos=y==1;neg=~pos
    d=z[pos,None]-z[neg]
    pair=w[pos,None]*w[neg]
    return float((pair*((d>0)+.5*(d==0))).sum()/pair.sum())


def score(f,y,p):
    w=equal(f);u,idx,c=np.unique(f,return_inverse=True,return_counts=True)
    ans=dict(charts=len(y),families=len(u),first_class_charts=int(y.sum()),
             second_class_charts=int((1-y).sum()),first_class_families=len(set(f[y==1])),
             second_class_families=len(set(f[y==0])))
    losses=[]
    for j,name in enumerate(("speed_only","speed_and_context")):
        z=p[:,j]
        ll=np.logaddexp(0.,z)-y*z
        losses.append(ll)
        ans[name]=dict(log_loss=float(w@ll),brier=float(w@(expit(z)-y)**2),auc=area(y,z,w))
    family_delta=np.bincount(idx,weights=losses[1]-losses[0])/c
    rng=np.random.default_rng(20261204)
    samples=rng.choice(family_delta,size=(2000,len(u))).mean(axis=1)
    ans["context_minus_speed_logloss"]=float(family_delta.mean())
    ans["paired_family_ci95"]=np.quantile(samples,[.025,.975]).tolist()
    return ans


def one(eligible,role,labels,features,source,private):
    keys=[];ys=[];multi=Counter()
    for k in sorted(eligible):
        a,b=marked(labels[k],source)
        if a and b:multi[role[k]]+=1
        if a!=b:keys.append(k);ys.append(int(a))
    f=np.array([eligible[k] for k in keys]);train=np.array([role[k]=="train" for k in keys])
    y=np.array(ys);x=np.log1p(np.array([features[k] for k in keys]))
    assert not set(f[train])&set(f[~train])
    folds=np.array([fold(k) for k in f])
    predicted=np.full((len(y),2),np.nan);fits=[]
    for j in range(5):
        use=train&(folds!=j) if j<4 else train
        valid=train&(folds==j) if j<4 else ~train
        if set(f[use])&set(f[valid]):raise ValueError("원곡 경계 오류")
        if not valid.any() or len(set(y[use]))!=2:raise ValueError("학습·채점 표식 부족")
        for n in (1,2):
            m=fit(x[use,:n],y[use],f[use])
            predicted[valid,n-1]=logits(m,x[valid,:n])
            fits.append(dict(fold=j,inputs=n,ntrain=int(use.sum()),train_families=len(set(f[use])),**m))
    assert np.isfinite(predicted).all()
    log=dict(keys=keys,family=f.tolist(),is_train=train.tolist(),class_indicator=ys,fold=folds.tolist(),
             predicted_log_odds=predicted.tolist(),fits=fits)
    once(private/(source+"-fits.json"),log)
    return dict(excluded_both=dict(multi),fits=len(fits),
                development_oof=score(f[train],y[train],predicted[train]),
                prior_selection=score(f[~train],y[~train],predicted[~train]))


def run(private,cache,out):
    root=private/"passage-blind-20261204"
    allowed,role,labels,scopes=panel(private)
    origin=json.loads((cache.parent/"manifest.json").read_bytes())
    if origin["features_sha256"]!=sha(cache) or origin["all"]["charts"]!=7188:
        raise ValueError("물리 특징 동결 지문 또는 원본 수 불일치")
    rows=table(cache)
    if not {"md5","speed","context"}<=set(rows[0]):raise ValueError("특징 열 미확정")
    features={r["md5"]:(float(r["speed"]),float(r["context"])) for r in rows}
    if len(features)!=len(rows) or not set(allowed)<=features.keys():raise ValueError("대상 특징 누락")
    vals=np.array([features[k] for k in allowed])
    if not np.isfinite(vals).all() or np.any(vals<0):raise ValueError("특징 전처리 입력 오류")
    target=root/"contexttransfer";target.mkdir(exist_ok=True)
    meta=dict(features_sha256=sha(cache),protocol_sha256=sha(HERE/"protocol.md"),feature_count_max=2,
              population=scopes,unlabeled_as_negative=False,chart_selection_by_feature=False,
              data_hashes={str(p.relative_to(private)):sha(p) for p in (
              root/"frozen.json", private/"tabletransfer/splits.tsv",
              private/"radarlearn-20261204/data/external/old-crosswalk.tsv",private/"radarlearn-20261204/data/external/charts.tsv",
              private/"radarlearn-20261204/data/train/labels.tsv",private/"radarlearn-20261204/data/select/labels.tsv",
              private/"radarlearn-20261204/jackruns/sources/train.tsv",private/"radarlearn-20261204/jackruns/sources/sealed-v3/select.tsv")})
    once(target/"identity.json",meta)
    data={s:one(allowed,role,labels,features,s,target) for s in ("specialist","comments")}
    meta["direct_targets"]={r:{a:sum(any(v[0]==a for v in labels[k]["primary"]|labels[k]["positive"])
        for k in allowed if role[k]==r) for a in ("TECH","JACK","CHORD")} for r in ("train","select")}
    result=dict(identity=meta,labels=data,new_settings=1,model_fits=sum(x["fits"] for x in data.values()),
                external_holdout_labels=0,review_response_inputs=0,calibration_to_HARD_gauge=0)
    once(target/"result.json",result)
    if out:once(out,result)
    for task,r in data.items():
        for s in ("development_oof","prior_selection"):
            m=r[s];print(task,s,m["first_class_charts"],m["second_class_charts"],m["context_minus_speed_logloss"],m["paired_family_ci95"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    p.add_argument("--features",type=Path)
    p.add_argument("--public",type=Path)
    q=p.parse_args();private=q.private.resolve()
    run(private,q.features.resolve() if q.features else private/"passage-blind-20261204/contextfeature/features.tsv",
        q.public.resolve() if q.public else None)
