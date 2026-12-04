"""모든 입력 시각만 동일한 개발 차분 군집의 예측 한계와 S의 원곡군 제외 예측을 대조한다."""
import argparse
import csv
import hashlib
from itertools import combinations
import json
from pathlib import Path
import numpy as np
from check import HERE, analyze


def count_strict(y,p):
    return int(np.count_nonzero((y<=2800)&(abs(y-p)<np.where(y<2500,30,20))))


def optimal_hits(y):
    # 각 허용 구간의 가장 낮은 표시값을 확인하면 최대 중첩에 도달할 수 있다.
    starts=y[y<=2800]-np.where(y[y<=2800]<2500,30,20)+1
    return max((count_strict(y,x) for x in starts),default=0)


def inspect(prepared,oof):
    groups=[]
    broad=analyze(prepared,time_groups=groups)
    with np.load(prepared/"s_inputs.npz",allow_pickle=False) as data:
        dev=data["dev"];md=data["md"][dev];family=data["family"][dev];fold=data["fold"][dev]
        y=data["Y"][dev];attr=data["L"][dev][:,[30,34,35,36,37]]
    with oof.open() as f: rows={r["md5"]:r for r in csv.DictReader(f,delimiter="\t")}
    if rows.keys()!=set(md):raise ValueError("S OOF 예측과 개발 차분 MD5 집합 불일치")
    pred=np.empty_like(y)
    for i,k in enumerate(md):
        r=rows[k]
        if int(r["fold"])!=fold[i]:raise ValueError("다른 분할에서 얻은 S OOF 예측")
        pred[i]=[r["base_easy"],r["base_hard"]]
    if not np.isfinite(pred).all():raise ValueError("S OOF 값 누락")
    yc,pc=np.rint(100*y),np.rint(100*pred)
    full_mae=np.nanmean(abs(yc-pc),axis=0)/100
    if not np.array_equal(np.round(full_mae,5),[.92956,.80458]):raise ValueError("v53S 개발 OOF MAE 불일치")
    duplicate=sum(len(g) for g in groups)
    pairs=list(pair for g in groups for pair in combinations(g,2))
    assert len(pairs)==broad["checks"]["time_only"]["pairs"] and len({i for g in groups for i in g})==duplicate
    lamp_summary={}
    per_group=[]
    for j,lamp in enumerate(("easy","hard")):
        absolute=[]; real=[]; n_optimal=n_s=sup=0
        orders={"correct":0,"reversed":0,"tied_prediction":0,"tied_reference":0}
        for members in groups:
            indices=np.asarray(members)[np.isfinite(y[members,j])]
            if len(indices)<2:continue
            target=yc[indices,j].astype(int); p=pc[indices,j].astype(int)
            median=np.median(target)
            absolute.extend(abs(target-median));real.extend(abs(target-p))
            best=optimal_hits(target)
            n_optimal+=best;n_s+=count_strict(target,p);sup+=int((target<=2800).sum())
            for a,b in combinations(range(len(target)),2):
                dy=target[a]-target[b];dp=p[a]-p[b]
                key=("tied_reference" if dy==0 else "tied_prediction" if dp==0 else
                     "correct" if dy*dp>0 else "reversed")
                orders[key]+=1
            per_group.append(dict(lamp=lamp,charts=len(target),minimum=float(target.min()/100),
                                  maximum=float(target.max()/100),oracle_median=float(median/100),
                                  oracle_mae=round(float(np.mean(abs(median-target))/100),5),oracle_hits=best,
                                  s_mae=round(float(np.mean(abs(target-p))/100),5),s_hits=count_strict(target,p)))
        lamp_summary[lamp]=dict(rated_duplicate_charts=len(real),rated_clusters=sum(r["lamp"]==lamp for r in per_group),
            strict_eligible=sup,oracle_hits_max=n_optimal,s_hits=n_s,
            timing_only_cluster_min_mae=round(float(np.mean(absolute)/100),7),
            absolute_loss_sum=round(float(np.sum(absolute)/100),4),
            timing_only_all_dev_min_mae=round(float(np.sum(absolute)/100/np.isfinite(y[:,j]).sum()),7),
            s_oof_cluster_mae=round(float(np.mean(real)/100),7),s_oof_order=orders)
    controlled={}
    for name,sel in (("time_and_total_notes",[0]),("time_and_note_count_and_gauge",[0,1,2,3,4])):
        same=[(a,b) for a,b in pairs if np.array_equal(attr[a,sel],attr[b,sel])]
        controlled[name]=dict(pairs=len(same),rated_easy=sum(int(np.isfinite(y[[a,b],0]).all()) for a,b in same),
                              rated_hard=sum(int(np.isfinite(y[[a,b],1]).all()) for a,b in same))
    return dict(time_only_clusters=len(groups),charts_in_time_only_clusters=duplicate,
                families_in_time_only_clusters=len({family[i] for g in groups for i in g}),
                timing_pairs=len(pairs),oof_sha256=hashlib.sha256(oof.read_bytes()).hexdigest(),
                scopes=lamp_summary,conditions=controlled,cluster_statistics=per_group)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("prepared",type=Path);p.add_argument("oof",type=Path)
    p.add_argument("--check",action="store_true");a=p.parse_args()
    data=json.dumps(inspect(a.prepared,a.oof),indent=2,sort_keys=True)+"\n"
    if a.check:
        if data!=(HERE/"time_only.json").read_text():raise SystemExit("시간 군집 집계 불일치")
        print("시간만 같은 차분과 S OOF 집계가 보관본과 일치합니다.")
    else: print(data,end="")


if __name__=="__main__":
    main()
