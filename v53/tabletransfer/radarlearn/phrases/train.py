"""근거가 허용된 원곡의 표 소속과 독립 합성 대조에서 DELAY의 동작 비용을 직접 적합한다."""
import argparse
import csv
from collections import defaultdict
import hashlib
import itertools
import json
import os
from pathlib import Path
import sqlite3

# 다중 BLAS가 병렬 실험과 CPU를 경합하지 않게 한다.
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
import numpy as np
from scipy.optimize import minimize
from extract import HERE, MOTIONS, MOMENTS, digest

AXES="NOTES TECH DELAY JACK CHORD STAMINA SCRATCH SOF-LAN".split()
CORE=[0,1,2,3,4,6]
OTHERS=[0,1,3,4,6]
COLUMNS=["s_delay",*[f"{m}_{n}" for m in MOTIONS for n in MOMENTS]]
def table(p):
    with p.open() as f:return list(csv.DictReader(f,delimiter="\t"))

def write_json(p,val):
    tmp=p.with_suffix(".tmp")
    tmp.write_text(json.dumps(val,indent=2,allow_nan=False)+"\n")
    os.replace(tmp,p)

def load_role(base,role,native,features,shuffle):
    if role not in ("train","select"):raise ValueError("개발·선발 이외 자료 금지")
    lab=defaultdict(set);tags=defaultdict(set)
    for r in table(base/role/"labels.tsv"):
        if r["evidence"] in ("positive","primary"):lab[r["md5"]].add(r["axis"])
        if r["evidence"] == "mention":tags[r["md5"]].add(r["axis"])
    charts=table(base/role/"charts.tsv")
    md=[r["md5"] for r in charts]
    if any(r["role"]!=role or r["blind30_family"]!="0" or r["legacy_family"]!="0" for r in charts):
        raise ValueError("보호 원곡 혼입")
    score=np.array([native[m] for m in md]); x=np.array([features[m][int(shuffle)] for m in md])
    y=[next(iter(lab[m])) if len(lab[m])==1 else "" for m in md]
    return dict(md=np.array(md),s=score,x=np.c_[score[:,2],x],family=np.array([r["family"] for r in charts]),
                fold=np.array([int(r["fold"]) for r in charts]),label=np.array([AXES.index(l) if l in AXES else -1 for l in y]),
                chord_mention=np.array(["CHORD" in tags[m] for m in md]))

def choices():
    # 동일 식의 출력 혼합 대신 서로 다른 입력 열에서 모든 계수를 다시 적합한다.
    other=("new_route","rhythm","crossing")
    groups=[g for n in range(1,4) for g in itertools.combinations(other,n)]
    groups.append((*other,"chord_transfer"))
    for m,n,g,base,anchor,margin,syn in itertools.product(MOMENTS,MOMENTS,groups,(True,False),
                                                  (.04,.35,1.6),(.025,.1),(0.,.75)):
        columns=(["s_delay"] if base else [])+["distributed_"+m]+[f"{a}_{n}" for a in g]
        yield (columns,anchor,margin,syn)

def arrays(private,out):
    native={r["md5"]:[float(r["axis_"+a.lower().replace("-","")]) for a in AXES]
            for r in table(private/"tabletransfer/native.tsv")}
    feat={r["md5"]:[[float(r[p+c]) for c in COLUMNS[1:]] for p in ("","shuffle_")]
          for r in table(out/"features.tsv")}
    return native,feat

def controls(out):
    records=[]
    for line in (out/"controls.tsv").read_text().splitlines():
        family,kind,speed,*v=line.split()
        a=np.array(v,float);records.append((int(family),kind,float(speed),a[:8],np.r_[a[2],a[8:]]))
    return records

def synth_pairs(records):
    at={(fam,kind): (s,x) for fam,kind,speed,s,x in records if fam<80 and speed==1.}
    positive=[];norm=[]
    for fam in range(80):
        s,x=at[fam,"distributed"]
        for other in ("fixed","trill"):
            so,xo=at[fam,other]
            positive.append(x-xo);norm.append(max(1.,max(s[CORE]),max(so[CORE])))
    return np.array(positive)/np.array(norm)[:,None]

def preparation(d,keep,syn):
    x=d["x"][keep];s=d["s"][keep];label=d["label"][keep];fam=d["family"][keep]
    norm=np.maximum(1.,s[:,CORE].max(axis=1));z=x/norm[:,None]
    scale=np.sqrt(np.mean(z*z,axis=0))
    scale[scale==0.]=1.
    full=z/scale
    gram=full.T@full/len(z)
    usable=np.isin(label,CORE); lab=label[usable];scores=s[usable]
    sign=np.where(lab==2,1.,-1.)
    threshold=np.where(lab==2, scores[:,OTHERS].max(axis=1),scores[np.arange(len(scores)),lab])
    f=fam[usable]; w=np.zeros(len(f))
    for l in np.unique(lab):
        mask=lab==l
        _,idx,cnt=np.unique(f[mask],return_inverse=True,return_counts=True)
        w[mask]=1./cnt[idx]/len(cnt)
    w/=w.sum()
    return dict(A=full[usable]*sign[:,None],y=threshold*sign/norm[usable],w=w,G=gram,scale=scale,
                syn=syn/scale)

def solve(pre,cfg):
    names,anchor,margin,syn_weight=cfg
    cols=[COLUMNS.index(x) for x in names]
    a=pre["A"][:,cols]; y=pre["y"]+margin; w=pre["w"]
    sy=pre["syn"][:,cols]
    gram=pre["G"][np.ix_(cols,cols)]
    scale=pre["scale"][cols]; cross=pre["G"][cols,0]*pre["scale"][0]
    # 약라벨과 무관한 개발 원곡에서 실제 S 눈금의 변화도 적합 손실로 측정한다.
    prior=np.zeros(len(cols))
    if 0 in cols:prior[cols.index(0)]=pre["scale"][0]
    def objective(b):
        missing=np.minimum(0.,a@b-y)
        e=np.dot(w*missing,missing)+anchor*(b@gram@b-2*np.dot(cross,b))
        grad=2.*((w*missing)@a+anchor*(gram@b-cross))
        if syn_weight:
            residual=np.minimum(0.,sy@b-margin)
            e+=syn_weight*np.mean(residual**2)
            grad+=2*syn_weight*(residual@sy)/len(sy)
        diff=b-prior
        return e+.002*np.dot(diff,diff),grad+.004*diff
    fitted=minimize(objective,prior,jac=True,bounds=[(0.,None)]*len(cols),
                    method="L-BFGS-B",options=dict(maxiter=220,maxls=60,gtol=1e-8,ftol=1e-12))
    if not fitted.success:
        # 경첩의 경계에서 직선 탐색이 멈춘 경우 같은 볼록 목적함수를 재적합한다.
        fitted=minimize(objective,fitted.x,jac=True,bounds=[(0.,None)]*len(cols),
                        method="SLSQP",options=dict(maxiter=400,ftol=1e-12))
    if not fitted.success or not np.isfinite(fitted.x).all():raise ValueError("적합 실패 "+fitted.message)
    b=np.zeros(len(COLUMNS));b[cols]=fitted.x/scale
    return b

def metrics(d, pred):
    s=d["s"];lab=d["label"]
    by={}
    group_scores=[]
    for l in CORE:
        use=lab==l
        if not np.any(use):continue
        margin=(pred-s[:,OTHERS].max(axis=1)) if l==2 else (s[:,l]-pred)
        rate=float(np.mean(margin[use]>=0.))
        by[AXES[l]]=dict(n=int(use.sum()),hit=int((margin[use]>=0.).sum()),rate=rate)
        if l!=2:group_scores.append(rate)
    if "DELAY" not in by or not group_scores:raise ValueError("DELAY와 대조 양성 필요")
    t=(s[:,1]>=s[:,CORE].max(axis=1))
    cm=d["chord_mention"]
    new=np.maximum(1.,s[:,CORE].max(axis=1))
    return dict(by=by,pos=by["DELAY"]["rate"],other=float(np.mean(group_scores)),
                balanced=float((by["DELAY"]["rate"]+np.mean(group_scores))/2),tech_leads=int(t.sum()),
                tech_lost=int((t&(pred>s[:,1])).sum()),chord_mentions=int(cm.sum()),
                chord_mention_overturned=int((cm&(s[:,4]>=s[:,2])&(s[:,4]<pred)).sum()),
                rms=float(np.sqrt(np.mean(((pred-s[:,2])/new)**2))))

def evaluate(train,select,pre,splits,cfg):
    pred=np.zeros(len(train["s"]))
    for (_,test),fold in zip(splits,pre[:-1],strict=True):
        b=solve(fold,cfg);pred[test]=train["x"][test]@b
    b=solve(pre[-1],cfg)
    return dict(oof=metrics(train,pred),select=metrics(select,select["x"]@b),b=b.tolist())

def gate(r,baseline):
    margins=[]
    eligible=True
    for role in ("oof","select"):
        v=r[role];s=baseline[role]
        eligible &= v["pos"]>s["pos"] and v["other"]>=s["other"] and v["tech_lost"]==0
        margins.append(v["balanced"]-s["balanced"])
    return bool(eligible),min(margins),sum(margins)/2,-(r["oof"]["rms"]+r["select"]["rms"])/2

def candidate_prep(train,syn):
    fold=train["fold"]
    splits=[(fold!=f,fold==f) for f in sorted(set(fold))]
    for tr,te in splits:
        assert not set(train["family"][tr]) & set(train["family"][te])
    return splits,[preparation(train,tr,syn) for tr,_ in splits]+[preparation(train,np.ones(len(fold),bool),syn)]

def main(args):
    out=args.out;private=args.private;base=out.parent/"data"
    os.umask(0o077)
    files=[HERE/k for k in ("train.py","extract.py","probe.cpp","phrase.hpp","controls.cpp","protocol.md")]
    files += [base/r/f for r in ("train","select") for f in ("charts.tsv","labels.tsv")]
    files += [out/"controls.tsv",out/"features.tsv",private/"tabletransfer/native.tsv"]
    sources={str(p.relative_to(HERE)) if p.is_relative_to(HERE) else str(p.relative_to(private)):digest(p) for p in files}
    version=hashlib.sha256(json.dumps(sources,sort_keys=True).encode()).hexdigest()
    native,feat=arrays(private,out)
    train,sel=(load_role(base,r,native,feat,False) for r in ("train","select"))
    if set(train["family"]) & set(sel["family"]):raise ValueError("원곡군 겹침")
    syn=synth_pairs(controls(out));splits,pre=candidate_prep(train,syn)
    baseline=dict(oof=metrics(train,train["s"][:,2]),select=metrics(sel,sel["s"][:,2]))
    configs=list(choices())
    with sqlite3.connect(out/("fit-"+version+".sqlite")) as db:
        db.execute("create table if not exists fits (id integer primary key, result text not null)")
        seen=dict(db.execute("select id,result from fits"))
        for i,cfg in enumerate(configs):
            if i in seen:continue
            result=evaluate(train,sel,pre,splits,cfg)
            text=json.dumps(result,allow_nan=False)
            with db:db.execute("insert into fits values(?,?)",(i,text))
            seen[i]=text
            if (i+1)%100==0:print(i+1,len(configs),flush=True)
        all_results={i:json.loads(r) for i,r in seen.items()}
    best=max(all_results,key=lambda i:(gate(all_results[i],baseline),-i))
    best_res=all_results[best];best_gate=gate(best_res,baseline)
    shuffle_train,shuffle_sel=(load_role(base,r,native,feat,True) for r in ("train","select"))
    sh_split,sh_pre=candidate_prep(shuffle_train,syn)
    null=evaluate(shuffle_train,shuffle_sel,sh_pre,sh_split,configs[best])
    coefficients=np.array(best_res["b"])
    with (out/"predictions.tsv").open("w") as f:
        f.write("\t".join(["md5",*AXES])+"\n")
        for md,scores in sorted(native.items()):
            pred=scores[:]
            pred[2]=float(np.dot(np.r_[scores[2],feat[md][0]],coefficients))
            f.write("\t".join([md,*[format(v,".17g") for v in pred]])+"\n")
    freeze=dict(track="phrases",formula="nonnegative linear sum in tabulated physical units; S final displayed DELAY input",
                version=version,sources=sources,real_fits=len(configs)*(len(splits)+1),
                settings=len(configs),folds=len(splits),eligible=sum(gate(r,baseline)[0] for r in all_results.values()),
                frozen_id=best,parameters=configs[best],development_pass=best_gate[0],
                weights=dict(zip(COLUMNS,best_res["b"])),train_rows=len(train["s"]),select_rows=len(sel["s"]),
                train_families=len(set(train["family"])),select_families=len(set(sel["family"])),
                baseline=baseline,selected={k:best_res[k] for k in ("oof","select")},
                width_preserving_shuffle={k:null[k] for k in ("oof","select")},shuffle_fits=len(splits)+1,
                protected_labels_read=0,include_personal_labels=False,
                predictions_sha256=digest(out/"predictions.tsv"))
    write_json(out/"frozen.json",freeze)
    print("동결",best,best_gate,flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("private","out"):p.add_argument(k,type=Path)
    main(p.parse_args())
