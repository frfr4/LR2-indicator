"""같은 익명 선수의 두 BEST에서 게이지별 통과 비대칭만 계산한다."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import sys

for setting in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[setting]="1"

import numpy as np
from scipy.stats import binomtest

HERE=Path(__file__).resolve().parent
GAUGE=HERE.parents[1]
V53=HERE.parents[3]
sys.path.insert(0,str(GAUGE/"validation"))
from cohorts import cohorts,table
sys.path.insert(0,str(V53/"rounds"))
import common
from players_fit import ability,official_entries
from training import stars
from paired import load as observations

LAMPS={"EASY":2,"HARD":4}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def signed(row):
    return int(np.sign(row["B_only"]-row["A_only"]))


def summarize(a,b,cut,mask):
    pa=a[mask]>=cut;pb=b[mask]>=cut
    a_only=int(np.sum(pa&~pb));b_only=int(np.sum(~pa&pb))
    diff=a_only+b_only;n=len(pa)
    interval=binomtest(b_only,diff).proportion_ci(method="wilson") if diff else None
    return dict(common=n,A_only=a_only,B_only=b_only,both=int(np.sum(pa&pb)),neither=int(np.sum(~pa&~pb)),
                discordant=diff,B_only_given_discordant_95=[float(interval.low),float(interval.high)] if interval else None,
                pass_rate_B_minus_A=(b_only-a_only)/n if n else None)


def choose(q,md,train,family,score):
    scale=np.quantile(score[train],.75,axis=0)-np.quantile(score[train],.25,axis=0)
    index={k:i for i,k in enumerate(md)}
    targets=[index[k] for pair in q for k in pair]
    blocked={family[i] for i in targets}
    ids=np.flatnonzero(train)
    ranks=[ids[np.lexsort((md[ids],np.sum(((score[ids]-score[t])/scale)**2,axis=1)))] for t in targets]
    groups=[[] for _ in targets]
    for _ in range(12):
        for j in range(len(targets)):
            win=next(i for i in ranks[j] if family[i] not in blocked)
            groups[j].append(md[win]);blocked.add(family[win])
    return [list(zip(a,b,strict=True)) for a,b in zip(groups[::2],groups[1::2],strict=True)]


def user_strength(md,train,fam,ids,ref,user,item,best,who):
    anchors=train&~np.isin(fam,list(ids))
    result={}
    for gauge,cut in LAMPS.items():
        lamp=gauge.lower()
        valid=np.array([k in ref and ref[k].get("chartDiscrimination") is not None
                        and ref[k]["clearDifficulty"].get(lamp) is not None
                        and ref[k]["clearDifficultyStarRatings"].get(lamp) is not None for k in md])
        keep=anchors&valid
        slope=np.zeros(len(md));location=np.zeros(len(md))
        for i in np.flatnonzero(keep):
            slope[i]=ref[md[i]]["chartDiscrimination"]
            location[i]=ref[md[i]]["clearDifficulty"][lamp]
        use=keep[item]
        skill,count=ability(user[use],item[use],best[use]>=cut,slope,location,keep)
        flags=count>=8
        # 세 쌍 중 어느 하나라도 관측된 고유 선수가 사분위 경계를 한 번씩만 결정한다.
        bounds=np.quantile(skill[flags&who],[.25,.5,.75])
        result[gauge]=(np.where(flags,np.searchsorted(bounds,skill,side="right"),-1),skill,
                       dict(anchors=int(keep.sum()),anchor_records=int(use.sum()),eligible_panel=int(np.sum(flags&who))))
    return result


def examine(private,answers):
    prompt=GAUGE/"게이지비교.md"
    wanted=re.findall(r"md5=([0-9a-f]{32})",prompt.read_text())
    assert len(wanted)==len(set(wanted))==6
    questions=list(zip(wanted[::2],wanted[1::2],strict=True))
    md,train,family,_,_=cohorts(private)
    idx={k:i for i,k in enumerate(md)}
    case_families={family[idx[k]] for k in wanted}
    assert len(case_families)==6
    run=private/"repro/run"
    native=private/"tabletransfer/native.tsv"
    data={r["md5"]:r for r in table(native)}
    score=np.array([[float(data[k][col]) for col in ("s_easy","s_hard")] for k in md])
    analogs=choose(questions,md,train,family,score)
    analog_ids=[k for sample in analogs for qr in sample for k in qr]
    assert len({family[idx[k]] for k in analog_ids})==72
    assert not case_families&{family[idx[k]] for k in analog_ids}
    subjects=wanted+analog_ids
    lookup={k:i for i,k in enumerate(subjects)}
    path=run/"observations.zip";keys,u,item,lamp=observations(path)
    sel=np.array([lookup.get(k,-1) for k in keys])[item];obs=sel>=0
    grid=np.zeros((len(subjects),int(u.max())+1),dtype=np.uint8)
    grid[sel[obs],u[obs]]=lamp[obs]
    assert int(np.count_nonzero(grid))==int(obs.sum()) and lamp[obs].min()>0
    cards=[]
    for j in range(3):
        a,b=grid[2*j:2*j+2];cards.append((a>0)&(b>0))
    panel_counts=np.sum(cards,axis=0)
    output=dict(observations_sha256=sha(path),membership=dict(
        common_by_pair=[int(m.sum()) for m in cards],union=int(np.sum(panel_counts>0)),
        pair_memberships=int(panel_counts.sum()),in_one=int(np.sum(panel_counts==1)),
        in_two=int(np.sum(panel_counts==2)),in_all_three=int(np.sum(panel_counts==3))),
        target_overlap=dict(strict_train=int(sum(train[idx[k]] for k in wanted)),distinct_families=6),
        comparisons={},nearby={},strata={},anchors={},fits_to_review=0)
    for j,(qr,mask) in enumerate(zip(questions,cards,strict=True),1):
        a,b=(grid[lookup[k]] for k in qr)
        vals={g:summarize(a,b,gate,mask) for g,gate in LAMPS.items()}
        for g,stats in vals.items():
            stats["A_recorded_total"]=int(np.sum(a>0));stats["B_recorded_total"]=int(np.sum(b>0))
        output["comparisons"][str(j)]=vals
    for j,pairs in enumerate(analogs,1):
        result={}
        for g,gate in LAMPS.items():
            raw=[]
            for x,y in pairs:
                a,b=grid[lookup[x]],grid[lookup[y]]
                raw.append(summarize(a,b,gate,(a>0)&(b>0)))
            adequate=[r for r in raw if r["common"]>=50 and r["discordant"]>=10]
            arr=[signed(r) for r in adequate]
            result[g]=dict(nominal=len(raw),adequate=len(adequate),A_harder=arr.count(1),
                           B_harder=arr.count(-1),same=arr.count(0),
                           median_common=float(np.median([r["common"] for r in raw])))
        output["nearby"][str(j)]=result
    # 개인 식별자·원문, 추정 지력 숫자는 공개 출력에 넣지 않는다.
    ref=official_entries(run/"entries.json")
    cols=np.array([idx.get(k,-1) for k in keys])[item];use=cols>=0
    strength=user_strength(md,train,family,case_families,ref,u[use],cols[use],lamp[use],panel_counts>0)
    mapping=np.array(json.loads((run/"mapping.json").read_bytes()))
    output["near_both_public_levels"]={}
    for g,(quarter,skill,details) in strength.items():
        star_skill=stars(skill,mapping)
        output["anchors"][g]=details
        for j,mask in enumerate(cards,1):
            a,b=grid[2*j-2:2*j]
            a_md,b_md=questions[j-1]
            levels=[ref[k]["clearDifficultyStarRatings"][g.lower()] for k in (a_md,b_md)]
            near=mask & (quarter>=0) & (abs(star_skill-levels[0])<=1.) & (abs(star_skill-levels[1])<=1.)
            output["near_both_public_levels"].setdefault(str(j),{})[g]=summarize(a,b,LAMPS[g],near)
            output["strata"].setdefault(str(j),{})[g]={
                tag:summarize(a,b,LAMPS[g],mask&(quarter==category))
                for category,tag in enumerate(("below_8","Q1","Q2","Q3","Q4"),-1)}
    explicit=table(answers)
    marked={(r["pair"],r["gauge"]):r["harder"] for r in explicit}
    if len(marked)!=len(explicit) or not all(k in ("A","B","similar") for k in marked.values()):
        raise ValueError("게이지별 명시 응답 식별 오류")
    counts=dict(agrees=0,opposes=0,best_tie=0);distinct=set()
    for (group,g),response in marked.items():
        sign=signed(output["comparisons"][group][g]);distinct.add(group)
        if sign==0:counts["best_tie"]+=1
        elif (sign==1 and response=="A") or (sign==-1 and response=="B"):counts["agrees"]+=1
        else:counts["opposes"]+=1
    output["explicit_summary"]=dict(judgments=len(marked),pairs=len(distinct),**counts)
    return output


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    p.add_argument("answers",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    result=examine(a.private.resolve(),a.answers.resolve())
    a.output.write_text(json.dumps(result,sort_keys=True,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
