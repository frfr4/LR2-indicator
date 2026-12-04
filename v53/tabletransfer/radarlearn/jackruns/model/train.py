"""원곡군과 실제 시계를 고정해 짧고 긴 재타의 JACK 기여를 직접 적합한다."""
import argparse
from collections import Counter, defaultdict
import csv
import fcntl
import hashlib
import itertools
import json
import os
from pathlib import Path
import sys

import numpy as np
from scipy.optimize import minimize

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"matched"))
from collect import boundary

AXES=("NOTES","TECH","DELAY","JACK","CHORD","STAMINA","SCRATCH","SOF-LAN")
RIVALS=[j for j in range(8) if j!=3]
TYPES=("noncyclic_rate","noncyclic_fixed_rate","noncyclic_changed_rate",
       "noncyclic_kb_samehand_rate","noncyclic_pad_samehand_rate")
FEATURES=[prefix+"_"+kind for prefix in ("run2","run3","run4","run5p") for kind in TYPES]
REG=(.01,.05,.20,.80)
ANCHOR=(.10,.50,2.)
PRESERVE=(.75,2.5)
MODES=("length","pooled","shuffle","scale")


def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def read(path):
    with path.open() as f:return list(csv.DictReader(f,delimiter="\t"))


def write(path,data):
    tmp=path.with_suffix(path.suffix+".partial")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    tmp.replace(path)


def table(path,fields,rows):
    tmp=path.with_suffix(path.suffix+".partial")
    with tmp.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,delimiter="\t",lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def cohorts(data):
    train,border=boundary(data)
    cross=read(data/"external/old-crosswalk.tsv")
    ext={r["family"] for r in read(data/"external/charts.tsv")}
    roles=defaultdict(set)
    for r in cross:roles[r["family"]].add(r["old_role"])
    selection={r["md5"]:r for r in cross if r["old_role"]=="select" and
               r["family"] not in ext and roles[r["family"]]=={"select"}}
    if (len(train),len(selection))!=(2067,458):raise ValueError("동결 원곡군 수 변경")
    return train,selection,border


def even(identities):
    counts=Counter(identities)
    return np.array([1/(len(counts)*counts[k]) for k in identities])


class Panel:
    def __init__(self,indices,families,tags,axes):
        self.ii=np.asarray(indices)
        self.fams=families[self.ii]
        z=axes[self.ii]
        self.tags=tags[self.ii]
        self.plus=np.where(self.tags[:,3])[0]
        self.plus_w=even(self.fams[self.plus])
        self.plus_edge=np.sort(z[:,RIVALS],axis=1)[self.plus,-2]/100
        self.other_refs=np.argwhere(self.tags & (np.arange(8)!=3))
        self.other_w=even(self.fams[self.other_refs[:,0]])
        # JACK alone can remove an originally supported top-two target only when
        # exactly one other fixed axis already outranks it.
        guard=[]
        for i,a in self.other_refs:
            others=z[i,RIVALS]
            if (others>z[i,a]).sum()==1 and z[i,3]<=z[i,a]:
                guard.append((i,a))
        g=np.array(guard,int).reshape((-1,2))
        self.guard=g[:,0]
        self.guard_edge=z[g[:,0],g[:,1]]/100
        self.guard_w=even(self.fams[self.guard])
        self.all_w=even(self.fams)
        self.z=z

    def metrics(self,values):
        z=self.z.copy()
        z[:,3]=np.floor(100*values+.5)/100
        # Tiny floating-point noise does not break displayed ties.
        top2=(z[:,:,None]>z[:,None,:]).sum(axis=1)<2
        other=top2[self.other_refs[:,0],self.other_refs[:,1]]
        tech_was=self.z[:,1]==self.z.max(axis=1)
        return dict(jack=float(self.plus_w@top2[self.plus,3]),
                    other=float(self.other_w@other),
                    tech_lost=int(np.sum(tech_was & (z[:,1]<z.max(axis=1)))),
                    drift=float(self.all_w@np.abs(values-self.z[:,3])),
                    positives=len(self.plus),other_tags=len(self.other_refs))


def fit(X,old,panel,reg,anchor,guard):
    idx=panel.ii
    u=X[idx]
    scale=np.sqrt(np.mean(u*u,axis=0))
    scale[scale==0]=1
    x=np.column_stack([old[idx]/100,u/scale])
    prior=np.zeros(x.shape[1]);prior[0]=1
    target=old[idx]/100
    pos=x[panel.plus]
    protect=x[panel.guard]
    def loss(beta):
        plus=np.minimum(pos@beta-panel.plus_edge-.0001,0.)
        minus=np.maximum(protect@beta-panel.guard_edge,0.)
        shift=x@beta-target
        penalty=beta-prior
        cost=(panel.plus_w@(plus*plus)+guard*(panel.guard_w@(minus*minus))+
              anchor*(panel.all_w@(shift*shift))+reg*(penalty@penalty))
        grad=(pos.T@(panel.plus_w*plus)+guard*(protect.T@(panel.guard_w*minus))+
              anchor*(x.T@(panel.all_w*shift))+reg*penalty)
        return cost,2*grad
    result=minimize(loss,prior,jac=True,bounds=[(0,None)]*len(prior),method="L-BFGS-B",
                    options={"ftol":1e-12,"gtol":1e-7,"maxiter":750,"maxls":45})
    if not result.success:raise ValueError(result.message)
    return np.r_[result.x[0],100*result.x[1:]/scale],result.nit


def predict(coef,x,old):
    return coef[0]*old+x@coef[1:]


def inputs(p):
    run=p/"jackruns-20261204"
    data=p/"radarlearn-20261204/data"
    train,sel,border=cohorts(data)
    a=p/"radarlearn-20261204/returns/real.npz"
    b=run/"model/external-raw.tsv"
    with np.load(a,allow_pickle=False) as orig:
        keys=list(map(str,orig["md5"]))
        axis=list(orig["axis"])
        raw=list(orig["base"])
    external=read(b)
    n=len(keys)
    keys.extend(r["md5"] for r in external)
    raw.extend(float(r["JACK"]) for r in external)
    for r in external:
        line=[float(r[k]) for k in AXES]
        line[3]=np.floor(100*line[3]+.5)/100
        axis.append(line)
    axis=np.array(axis)
    raw=np.array(raw)
    if len(set(keys))!=7188 or n!=6420 or np.max(np.abs(axis[:,3]-np.floor(raw*100+.5)/100))>1e-8:
        raise ValueError("S 원시·표시 또는 MD5 불일치")
    features={}
    for mode,name in [("length","features"),("shuffle","shuffle")]:
        by={r["md5"]:r for r in read(run/(name+".tsv"))}
        if len(by)!=len(keys):raise ValueError("기대하는 7,188개 원본의 동작과 다릅니다")
        features[mode]=np.array([[float(by[k][c]) for c in FEATURES] for k in keys])
        if not np.isfinite(features[mode]).all() or np.any(features[mode]<0):raise ValueError(name)
    features["pooled"]=np.sum(features["length"].reshape(-1,4,len(TYPES))**4,axis=1)**.25
    features["scale"]=np.empty((len(keys),0))
    lookup={k:i for i,k in enumerate(keys)}
    membership=train|sel
    family=np.array([membership.get(md,{}).get("family","") for md in keys])
    tags=np.zeros((len(keys),len(AXES)),bool)
    for role,ids in (("train",train),("select",sel)):
        for r in read(data/role/"labels.tsv"):
            if r["md5"] in ids and r["evidence"] in ("positive","primary") and r["axis"] in AXES:
                tags[lookup[r["md5"]],AXES.index(r["axis"])]=True
    ti=np.array([lookup[k] for k in sorted(train)])
    si=np.array([lookup[k] for k in sorted(sel)])
    folds=np.array([int(hashlib.sha256(("jackruns-sealed-v1/"+f).encode()).hexdigest(),16)%4 for f in family[ti]])
    parts=[(Panel(ti[folds!=j],family,tags,axis),np.where(folds==j)[0]) for j in range(4)]
    files=[a,b,run/"features.tsv",run/"shuffle.tsv",data/"train/labels.tsv",data/"select/labels.tsv",
           data/"external/old-crosswalk.tsv",data/"external/charts.tsv",HERE/"protocol.md",Path(__file__)]
    identity={str(x.relative_to(p) if x.is_relative_to(p) else x.name):sha(x) for x in files}
    return keys,features,raw,axis,ti,si,Panel(ti,family,tags,axis),Panel(si,family,tags,axis),parts,identity,border


def rank(oo,ss,base):
    improvement=[(m["jack"]+m["other"]-b["jack"]-b["other"])/2 for m,b in zip((oo,ss),base)]
    other=min(m["other"]-b["other"] for m,b in zip((oo,ss),base))
    return min(improvement),other,-(oo["drift"]+ss["drift"])


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("private",type=Path)
    a=ap.parse_args()
    os.umask(0o077)
    p=a.private.resolve()
    out=p/"jackruns-20261204/model"
    out.mkdir(mode=0o700,parents=True,exist_ok=True)
    lock=(out/"fit.lock").open("a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    keys,models,raw,axis,ti,si,train,select,parts,identity,border=inputs(p)
    if (out/"identity.json").exists() and json.loads((out/"identity.json").read_text())!=identity:
        raise ValueError("기존 체크포인트 입력·소스 지문이 바뀌었습니다")
    write(out/"identity.json",identity)
    checkpoints=out/"fits"
    checkpoints.mkdir(exist_ok=True)
    base=[q.metrics(raw[q.ii]) for q in (train,select)]
    rows=[]
    chosen={}
    for mode in MODES:
        x=models[mode]
        for idx,params in enumerate(itertools.product(REG,ANCHOR,PRESERVE)):
            path=checkpoints/(mode+"-"+str(idx)+".json")
            if path.is_file():
                rec=json.loads(path.read_text())
            else:
                oof=np.zeros(len(ti))
                total_iter=0
                fold_coef=[]
                for subset,test in parts:
                    c,niter=fit(x,raw,subset,*params)
                    oof[test]=predict(c,x[ti[test]],raw[ti[test]])
                    fold_coef.append(c.tolist())
                    total_iter+=niter
                c,niter=fit(x,raw,train,*params)
                oo,ss=train.metrics(oof),select.metrics(predict(c,x[si],raw[si]))
                rec=dict(mode=mode,id=idx,reg=params[0],anchor=params[1],guard=params[2],
                         oof=oo,select=ss,iterations=total_iter+niter,
                         coefficient=c.tolist(),fold_coefficients=fold_coef)
                write(path,rec)
            rows.append(rec)
        candidates=[r for r in rows if r["mode"]==mode]
        chosen[mode]=max(candidates,key=lambda r:(*rank(r["oof"],r["select"],base),-r["id"]))
    c=chosen["length"]
    gates={}
    for i,panel in enumerate(("oof","select")):
        metric=c[panel]
        gates[panel]={"jack_1pp":metric["jack"]>=base[i]["jack"]+.01,
                      "other_preserved":metric["other"]>=base[i]["other"]-1e-12,
                      "tech_preserved":metric["tech_lost"]==0}
        for mode in ("pooled","shuffle","scale"):
            m=chosen[mode][panel]
            gates[panel]["both_over_"+mode]=metric["jack"]+metric["other"]>m["jack"]+m["other"]+1e-12
    passed=all(all(v.values()) for v in gates.values())
    pred=axis.copy()
    pred[:,3]=predict(np.array(c["coefficient"]),models["length"],raw)
    preds=out/"predictions.tsv"
    xs=out/"external-predictions.tsv"
    def output(path,lo,hi):
        table(path,("md5",*AXES),(dict(md5=keys[i],**{k:format(float(pred[i,j]),".17g") for j,k in enumerate(AXES)})for i in range(lo,hi)))
    output(preds,0,6420)
    output(xs,6420,len(keys))
    coeff_file=out/"coefficients.tsv"
    table(coeff_file,("feature","weight"),(dict(feature=f,weight=format(v,".17g"))for f,v in zip(("S_JACK_RAW",*FEATURES),c["coefficient"])))
    flat=[]
    for r in rows:
        q={k:r[k] for k in ("mode","id","reg","anchor","guard","iterations")}
        for split in ("oof","select"):
            q.update({split+"_"+k:v for k,v in r[split].items()})
        flat.append(q)
    table(out/"settings.tsv",tuple(flat[0]),flat)
    chosen_summary={k:{a:b for a,b in r.items() if a not in ("coefficient","fold_coefficients")} for k,r in chosen.items()}
    unique=len({tuple(r["coefficient"]) for r in rows})
    summary=dict(new_settings=len(rows),oof_fits=4*len(rows),full_train_fits=len(rows),
                 unique_full_weight_vectors=unique,training=len(ti),selected_on=len(si),
                 training_families=len(set(train.fams)),selection_families=len(set(select.fams)),
                 selector="maximin_macro_then_preserve_then_drift_then_id",base=dict(zip(("oof","select"),base)),
                 selected=chosen_summary,gates=gates,development_pass=passed,tech_fit=False,
                 prediction_sha256=sha(preds),external_prediction_sha256=sha(xs),weights_sha256=sha(coeff_file),
                 settings_sha256=sha(out/"settings.tsv"),inputs=identity)
    write(out/"frozen.json",summary)
    print(json.dumps({k:summary[k] for k in ("new_settings","oof_fits","full_train_fits","unique_full_weight_vectors","gates","development_pass")}))


if __name__=="__main__":
    main()
