"""동결 구간의 국소 2자 선택만으로 원곡 분리 순위 적합을 3회 실행한다."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import tempfile

for flag in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","OMP_NUM_THREADS"):
    os.environ[flag]="1"

import numpy as np
from scipy.special import expit

HERE=Path(__file__).resolve().parent
FROZEN="dc92a843850805e0f6afc1651f4b5ef9e869f195f748c2f0e64be7290f72c9a8"
PRESENTED="a54479c28657c3bdfd8d9e416ab601992cc31e3b6dc8d5865da4128dbedba4d4"
COUNTS=("heads","rows","scratch","ln","adjacent_repeats","multi_repeats","four_plus_head_extensions","longest_direct")
FEATURES=(*COUNTS,"original_RMS_two_device_mean")
TOL=1.e-12


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write_once(path,data):
    encoded=(json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+"\n").encode()
    if path.exists():
        if path.read_bytes()!=encoded:raise ValueError("이미 동결된 저장 경로에 다른 내용이 있음")
        return
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(encoded)
    os.replace(f.name,path)


def records(base):
    f=base/"frozen.json";p=base/"presented.json"
    if sha(f)!=FROZEN or sha(p)!=PRESENTED:raise ValueError("응답 전 동결 입력 지문 불일치")
    data=json.loads(f.read_bytes())
    q=json.loads(p.read_bytes())
    if q["사전계산_SHA256"]!=FROZEN or q["게이지"]!="HARD" or q["구간진입가정"]!=80:
        raise ValueError("질문 조건 변경")
    with (base/"rank/explicit.tsv").open() as stream:
        labels=list(csv.DictReader(stream,delimiter="\t"))
    if len(labels)!=2 or len(data["pairs"])!=2:raise ValueError("두 원곡 비교가 필요함")
    features=[];tech=[];keys=[];directions=[]
    for i,(pair,answer) in enumerate(zip(data["pairs"],labels,strict=True),1):
        a,b=(pair["regions"][side] for side in ("A","B"))
        if (str(i),pair["md5"],pair["family"],str(a["bar"]),str(b["bar"]),"HARD","1234567","80")!=tuple(
              answer[k] for k in ("question","md5","family","side_A_bar","side_B_bar","gauge","layout","entry")):
            raise ValueError("응답과 동결 A/B 원곡·마디·게이지 불일치")
        if answer["harder"] not in ("A","B"):raise ValueError("방향이 정해진 응답만 허용")
        v=[];d=[]
        for target in (a,b):
            hands=target["S_head_weighted_effort"]
            pair_rms=np.array([hands[k]["original_RMS"] for k in ("keyboard","controller")])
            v.append([float(target[field]) for field in COUNTS]+[pair_rms.mean()])
            d.append(pair_rms)
        if abs(a["duration"]-b["duration"])>1e-8:raise ValueError("구간 길이 차이")
        features.append(v);tech.append(d);keys.append(pair["family"])
        directions.append(1 if answer["harder"]=="A" else -1)
    x=np.array(features)
    assert len(set(keys))==2 and x.shape==(2,2,9) and np.all(np.isfinite(x)&(x>=0))
    return x,np.array(tech),np.array(directions),keys


def fit(training,truth):
    log=np.log1p(training)
    scale=np.sqrt(np.mean(log**2,axis=(0,1)))
    usable=scale>0
    divisors=np.where(usable,scale,1.)
    signed=truth[:,None]*(log[:,0]-log[:,1])/divisors
    w=np.zeros(len(scale))
    for step in range(1,51):
        miss=expit(-signed@w)
        grad=w-signed.T@miss/len(signed)
        if np.max(np.abs(grad))<=1.e-12:break
        h=np.eye(len(w))+(signed.T*(miss*(1.-miss)))@signed/len(signed)
        w-=np.linalg.solve(h,grad)
    else:raise ValueError("고정 순위 손실 수렴 실패")
    assert np.all(w[~usable]==0) and np.all(np.isfinite(w))
    loss=np.mean(np.logaddexp(0.,-signed@w))+.5*(w@w)
    return w,divisors,dict(iterations=step-1,objective=float(loss),gradient_max=float(np.max(np.abs(grad))),
                            active_input_columns=int(np.sum(usable)),nonzero_weights=int(np.sum(abs(w)>TOL)))


def counts(margin,y):
    sign=np.where(abs(margin)<=TOL,0,np.sign(margin))
    return dict(compared=len(y),correct=int(np.sum(sign==y)),opposite=int(np.sum(sign==-y)),tie=int(np.sum(sign==0)))


def calc(base,target):
    x,device,y,family=records(base)
    out=base/"rank"
    prereg=sha(HERE/"protocol.md")
    spec=dict(feature_names=list(FEATURES),fixed_l2=1.,tolerance=TOL,input_sha256=FROZEN,
              presentation_sha256=PRESENTED,protocol_sha256=prereg)
    write_once(out/"spec.json",spec)
    held=[];full=[];models=[]
    for train,test in (([1],[0]),([0],[1]),([0,1],[0,1])):
        validation=len(train)==1
        if validation:
            assert not {family[i] for i in train}&{family[i] for i in test}
            poison=y.copy();poison[test]*=-1
            assert np.array_equal(poison[train],y[train])
        w,scale,audit=fit(x[train],y[train])
        d=(np.log1p(x[test,0])-np.log1p(x[test,1]))/scale
        forward=d@w
        reverse=((np.log1p(x[test,1])-np.log1p(x[test,0]))/scale)@w
        assert np.array_equal(forward,-reverse)
        if validation:held.extend(forward)
        else:full.extend(forward)
        models.append(dict(training=train,evaluation=test,coefficient=w.tolist(),scale=scale.tolist(),
                           margins=forward.tolist(),**audit))
    write_once(out/"fits.json",dict(spec=spec,families=family,models=models))
    d=x[:,0]-x[:,1]
    h=device[:,0]-device[:,1]
    comparisons=dict(heads=counts(d[:,COUNTS.index("heads")],y),
                     adjacent_repeats=counts(d[:,COUNTS.index("adjacent_repeats")],y),
                     S_RMS_mean=counts(d[:,-1],y),S_RMS_keyboard=counts(h[:,0],y),S_RMS_controller=counts(h[:,1],y))
    public=dict(spec=spec,families=2,pairs=2,passages=4,model_settings=1,actual_fits=3,held_fits=2,
                all_data_fits=1,held=counts(np.array(held),y),training=counts(np.array(full),y),
                baselines=comparisons,post_response_design=True,gauge_minima_observed=0,
                all_swaps_antisymmetric=True,candidate_selection_events=0)
    write_once(out/"aggregate.json",public)
    if target:write_once(target,public)
    print(json.dumps({k:public[k] for k in ("held","training","baselines")},ensure_ascii=False))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("base",type=Path,help="동결된 passage-blind-20261204 비공개 디렉터리")
    p.add_argument("--public",type=Path)
    a=p.parse_args()
    calc(a.base.resolve(),a.public.resolve() if a.public else None)
