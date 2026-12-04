"""동결한 S/대조 어댑터/교사 어댑터의 원곡군 제외 BEST 성공확률 검산."""
import argparse
import csv
import fcntl
import hashlib
import inspect
import io
import json
import os
from pathlib import Path

for flag in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[flag]="1"

import numpy as np
from scipy.special import expit
from nested_s import curve
from paired import load as observations
from player_check import latent
from lamp_intervals import atomic,encoded,sha

HERE=Path(__file__).resolve().parent
MODES=("public_common","unpublished_common","public_chart_slope")
MODELS=("S","matched","candidate")


def fingerprint(method):
    return hashlib.sha256(inspect.getsource(method).encode()).hexdigest()


def read_dev(root,oof):
    with (root/"splits.tsv").open() as f:
        split={r["md5"]:r for r in csv.DictReader(f,delimiter="\t")}
    saved=json.loads((oof/"result.json").read_bytes())
    if saved!=json.loads((HERE/"results/anchor-transfer.json").read_bytes()):
        raise ValueError("동결된 개발 후보가 아님")
    result={}
    for rep in ("select","confirm"):
        with np.load(oof/(rep+"-oof.npz"),allow_pickle=False) as z:
            keys=z["md5"].astype(str);scores=z["scores"]
        order=np.argsort(keys)
        keys=keys[order];scores=scores[order]
        if len(keys)!=1568 or len(set(keys))!=len(keys) or scores.shape!=(len(keys),2,3):
            raise ValueError("개발 OOF 차분/예측 불일치")
        if any(split[k]["role"]!="historical_train" or split[k]["old_fold"] not in ("0","1","2","3") for k in keys):
            raise ValueError("보호 원곡이 BEST 비교에 들어옴")
        if not np.array_equal(np.isfinite(scores),np.repeat(np.isfinite(scores[:,:,0,None]),3,axis=2)):
            raise ValueError("비교 가능한 세 모형의 램프가 다름")
        result[rep]=(keys,scores)
    if not np.array_equal(result["select"][0],result["confirm"][0]):
        raise ValueError("개발 분할 MD5 불일치")
    return result,np.array([split[k]["family"] for k in keys])


def aligned_masks(root,tag,keys,fam,scores,manifest):
    p=root/"nested-s"/(tag+".npz")
    if sha(p)!=manifest["splits"][tag]["sha256"]:raise ValueError("S 기준 분할 지문 오류")
    with np.load(p,allow_pickle=False) as z:
        md=z["md5"].astype(str);order=np.argsort(md)
        train=z["train"][order];val=z["val"][order];base=z["base"][order]
        if not np.array_equal(md[order],keys) or not np.array_equal(z["family"][order],fam):
            raise ValueError("곡군 연결 또는 MD5 순서 불일치")
    if not np.array_equal(train,~val) or set(fam[train])&set(fam[val]):
        raise ValueError("원곡군 차단 오류")
    for j in range(2):
        ok=val&np.isfinite(scores[:,j,0])
        if not np.array_equal(scores[ok,j,0],base[ok,j]):raise ValueError("실제 OOF S 불일치")
    return train,val


def support(prepared,keys):
    # 원래 레코드/차분 조인 규칙을 사용하되, 보호 차분의 BEST는 이후 계산 배열에 넣지 않는다.
    raw,u,i,lamp=observations(prepared/"observations.zip")
    mapping={k:a for a,k in enumerate(keys)}
    item=np.array([mapping.get(k,-1) for k in raw],dtype=np.int32)[i]
    keep=item>=0
    if int(keep.sum())!=5047522:raise ValueError("기존 1,568차분의 BEST 수 불일치")
    return u[keep],item[keep],lamp[keep]


def official_roles(entries,keys,train,lamp):
    n=len(keys);anchors=np.zeros(n,dtype=bool);known=np.zeros(n,dtype=bool)
    a=np.zeros(n);b=np.zeros(n);val_slope=np.full(n,np.nan)
    for k,key in enumerate(keys):
        row=entries.get(key)
        if row is None:continue
        params=row.get("clearDifficulty") or {}
        stars=row.get("clearDifficultyStarRatings") or {}
        known[k]=params.get(lamp) is not None and stars.get(lamp) is not None
        if not known[k]:continue
        if train[k]:
            anchors[k]=True;a[k]=float(row["chartDiscrimination"]);b[k]=float(params[lamp])
        else:
            # 실제 난도 숫자를 평가 확률에 쓰지 않는다. 공개 변별도는 별도로 분리한 대조에만 쓴다.
            val_slope[k]=float(row["chartDiscrimination"])
    if not np.isfinite(a[anchors]).all() or not np.isfinite(b[anchors]).all() or not np.all(a[anchors]>0):
        raise ValueError("기준곡 모수 누락")
    return anchors,a,b,known,val_slope


def one(gauge,j,keys,fam,train,val,scores,ref,stars,user,item,lamps,poison):
    n=len(keys);passed=lamps>=(2+2*j)
    anchors,a,b,known,official=official_roles(ref,keys,train,gauge)
    theta,counts=curve.ability(user,item,passed,a,b,anchors)
    if not np.all(anchors<=train) or set(fam[anchors])&set(fam[val]):
        raise ValueError("외부 기준곡 누수")
    protected_replay=False
    if poison:
        altered=passed.copy();altered[val[item]]=~altered[val[item]]
        a2=a.copy();b2=b.copy();a2[val]=1.e6;b2[val]=-1.e6
        x2,c2=curve.ability(user,item,altered,a2,b2,anchors)
        if not np.array_equal(x2,theta) or not np.array_equal(c2,counts):
            raise ValueError("검증 원곡의 BEST·난도 교란에 지력이 변함")
        protected_replay=True
    common=float(np.median(a[anchors]))
    use=val[item]&np.isfinite(scores[item,j,0])&(counts[user]>=8)
    u=user[use];idx=item[use];y=passed[use];public=known[idx]
    bt=latent(scores[:,j,:],stars)
    shape=(len(MODES),n)
    supports=np.zeros(shape,dtype=np.int64);success=np.zeros(shape,dtype=np.int64)
    loss=np.zeros((*shape,len(MODELS))); people=np.zeros((len(MODES),len(counts)),dtype=bool)
    for m,(mask,specific) in enumerate([(public,False),(~public,False),(public,True)]):
        data=idx[mask];users=u[mask];outcomes=y[mask]
        slope=official[data] if specific else common
        if specific and not np.isfinite(slope).all():raise ValueError("공개 차분 변별도 누락")
        supports[m]=np.bincount(data,minlength=n)
        success[m]=np.bincount(data,weights=outcomes,minlength=n)
        people[m,users]=True
        for k in range(3):
            p=expit(slope*(theta[users]-bt[data,k]))
            loss[m,:,k]=np.bincount(data,weights=(p-outcomes)**2,minlength=n)
    return dict(n=supports,success=success,loss=loss,people=np.packbits(people,axis=1),
                anchors=int(anchors.sum()),anchor_families=len(set(fam[anchors])),anchor_records=int(counts.sum()),
                users_eligible=int((counts>=8).sum()),common_slope=common,poison=protected_replay,
                eligible_before_history=int((val[item]&np.isfinite(scores[item,j,0])).sum()))


def aggregate(foldpaths,fam):
    n=np.zeros((len(MODES),len(fam)),dtype=np.int64);success=np.zeros_like(n)
    loss=np.zeros((*n.shape,len(MODELS)));people=None;details=[]
    for f in foldpaths:
        with np.load(f,allow_pickle=False) as z:
            if np.any((n>0)&(z["n"]>0)):raise ValueError("동일 차분이 두 검증 fold에 나타남")
            n+=z["n"];loss+=z["loss"];success+=z["success"]
            people=z["people"] if people is None else people|z["people"]
            details.append({k:z[k].item() for k in ("anchors","anchor_families","anchor_records","users_eligible",
                                                     "common_slope","poison","eligible_before_history")})
    groups={}
    for m,mode in enumerate(MODES):
        take=n[m]>0;support=n[m,take]
        subloss=loss[m,take];raw=subloss.sum(axis=0)/support.sum()
        charts=(subloss/support[:,None]).mean(axis=0)
        distinct,inv=np.unique(fam[take],return_inverse=True)
        delta=subloss[:,2]-subloss[:,0];dchart=(subloss[:,2]-subloss[:,0])/support
        def uncertainty(numerator,denom):
            rng=np.random.default_rng(20261205)
            amount=np.bincount(inv,weights=numerator)
            mass=np.bincount(inv,weights=denom)
            boot=rng.integers(0,len(distinct),size=(2000,len(distinct)))
            return (np.quantile(amount[boot].sum(axis=1)/mass[boot].sum(axis=1),[.025,.975])).tolist()
        groups[mode]=dict(charts=int(take.sum()),families=len(distinct),players=int(np.unpackbits(people[m]).sum()),
            records=int(support.sum()),observed_pass=float(success[m].sum()/support.sum()),
            record_brier={k:float(x) for k,x in zip(MODELS,raw)},chart_brier={k:float(x) for k,x in zip(MODELS,charts)},
            candidate_minus_s_record_ci95=uncertainty(delta,support),
            candidate_minus_s_chart_ci95=uncertainty(dchart,np.ones(len(dchart))))
    return dict(by_scope=groups,folds=details)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("root","prepared","oof","public"):p.add_argument(k,type=Path)
    a=p.parse_args();os.umask(0o077)
    root=a.root.resolve();prepared=a.prepared.resolve();oof=a.oof.resolve()
    if root.is_relative_to(HERE.parents[1]) or oof.is_relative_to(HERE.parents[1]):raise ValueError("개인 원본 경로 필요")
    frozen,fam=read_dev(root,oof);keys=frozen["select"][0]
    user,item,lamps=support(prepared,keys)
    ref=curve.official_entries(prepared/"entries.json")
    mapping=np.array(json.loads((prepared/"mapping.json").read_bytes()))
    if mapping.shape!=(25,) or np.any(np.diff(mapping)<=0):raise ValueError("별 척도 매핑 오류")
    manifest=json.loads((root/"nested-s/manifest.json").read_bytes())
    metadata=dict(code=sha(Path(__file__)),ability=fingerprint(curve.ability),latent=fingerprint(latent),
                  oof={rep:sha(oof/(rep+"-oof.npz")) for rep in frozen},
                  inputs={p.name:sha(p) for p in [root/"splits.tsv",root/"nested-s/manifest.json",prepared/"entries.json",
                                               prepared/"observations.zip",prepared/"mapping.json"]},candidate=oof.name)
    stamp=hashlib.sha256(encoded(metadata)).hexdigest();job=root/"anchor-best"/stamp;job.mkdir(exist_ok=True,parents=True)
    with (job/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        atomic(job/"identity.json",encoded(metadata))
        report=dict(identity=stamp,source_candidate=oof.name,raw_development_best_records=len(item),charts=len(keys),
                    families=len(set(fam)),probability="expit(slope * (ability - latent(predicted_star)))",
                    minimum_anchor_history=8,ability_fits=16,parameter_searches=0,protected_charts_used=0,
                    replications=0,partitions={})
        for rep,(_,scores) in frozen.items():
            group={}
            for j,gauge in enumerate(("easy","hard")):
                folds=[];seen=np.zeros(len(keys),int)
                for i in range(4):
                    tag=rep+str(i);train,val=aligned_masks(root,tag,keys,fam,scores,manifest)
                    seen+=val;file=job/(tag+"-"+gauge+".npz");folds.append(file)
                    if file.exists():continue
                    data=one(gauge,j,keys,fam,train,val,scores,ref,mapping,user,item,lamps,rep=="select" and i==0)
                    out=io.BytesIO();np.savez_compressed(out,**data);atomic(file,out.getvalue())
                    print(tag,gauge,"완료",flush=True)
                if not np.all(seen==1):raise ValueError("OOF 검증 원곡 누락·중복")
                group[gauge]=aggregate(folds,fam)
                report["replications"]+=sum(int(v["poison"]) for v in group[gauge]["folds"])
            report["partitions"][rep]=group
        atomic(job/"result.json",encoded(report))
        atomic(a.public,encoded(report))
        print(job,flush=True)


if __name__=="__main__":main()
