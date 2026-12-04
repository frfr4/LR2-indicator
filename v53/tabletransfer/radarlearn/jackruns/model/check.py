"""동결 예측과 C++ 계수 가격을 대조하고, 짧은 재타의 개발군 원문 근거를 별도로 검산한다."""
import argparse
from collections import defaultdict
import csv
import io
import json
import os
from pathlib import Path
import subprocess

from train import AXES, FEATURES, boundary, cohorts, read, sha, table, write

import numpy as np


def check(private,price):
    run=private/"jackruns-20261204"
    out=run/"model"
    frozen=json.loads((out/"frozen.json").read_text())
    data=private/"radarlearn-20261204/data"
    train,_=boundary(data)
    vectors={r['md5']:r for r in read(run/"features.tsv")}
    charts={r['md5']:r for r in read(private/"tabletransfer/native.tsv")}
    keys=read(out/"predictions.tsv")+read(out/"external-predictions.tsv")
    with np.load(private/"radarlearn-20261204/returns/real.npz",allow_pickle=False) as a:
        s=dict(zip(a["md5"].astype(str),a["base"]))
    s.update({r["md5"]:float(r["JACK"]) for r in read(out/"external-raw.tsv")})
    probe=io.StringIO()
    w=csv.writer(probe,delimiter="\t",lineterminator="\n")
    w.writerow(("md5","S_JACK_RAW",*FEATURES))
    for r in keys:
        md=r["md5"]; x=vectors[md]
        w.writerow([md,format(s[md],".17g"),*(x[f] for f in FEATURES)])
    native=subprocess.run([price,out/"coefficients.tsv"],input=probe.getvalue(),text=True,capture_output=True,check=True)
    got=list(csv.DictReader(io.StringIO(native.stdout),delimiter="\t"))
    if [r["md5"] for r in got]!=[r["md5"] for r in keys]:raise ValueError("MD5 순서 불일치")
    ref=np.array([float(r["JACK"]) for r in keys])
    cpp=np.array([float(r["JACK_raw"]) for r in got])
    max_err=float(np.max(np.abs(cpp-ref)))
    if max_err>=1e-8 or np.any(np.floor(cpp*100+.5)!=np.floor(ref*100+.5)):raise ValueError("제품 경로 가격 불일치")
    labels=read(private/"radarlearn-20261204/jackruns/sources/train.tsv")
    assert all(r["md5"] in train for r in labels)
    positive=sorted({r["md5"] for r in labels if r["kind"]=="short_explicit"})
    posfamilies={train[m]["family"] for m in positive}
    controls={md for md,r in train.items() if r["family"] not in posfamilies}
    specs={md:np.log1p([float(charts[md]["motion_heads"]),float(charts[md]["motion_duration"])]) for md in train}
    pairs=[]
    for m in positive:
        q=min(controls,key=lambda md:(np.sum((specs[m]-specs[md])**2),md))
        cf=train[q]["family"];controls={md for md in controls if train[md]["family"]!=cf}
        pairs.append((m,q))
    if not pairs:raise ValueError("명시적인 짧은 재타 문구가 없습니다")
    alt={r["md5"]:r for r in read(run/"alternation/features.tsv")}
    if any(k not in alt for k in train):raise ValueError("실제 2·3블록 레인 인계 행이 누락됐습니다")
    def describe(xs):
        cols={}
        for name in ["count","hits","noncyclic_rate","noncyclic_changed_rate","noncyclic_kb_samehand_rate","noncyclic_pad_samehand_rate"]:
            for group,sizes in (("short",("2","3")),("long",("4","5p"))):
                rows=np.array([[float(vectors[k]["run"+n+"_"+name]) for n in sizes] for k in xs])
                cost=rows.sum(axis=1) if name in ("count","hits") else (rows**4).sum(axis=1)**.25
                cols[group+"_"+name]=float(np.median(cost))
        for key in ("switches","full_grip","continued","parallel_anchor"):
            measured=[1000*float(alt[md][key])/max(1,float(alt[md]["rows"])) for md in xs]
            cols["alternate_"+key+"_per_1000_key_rows"]=float(np.median(measured))
        return cols
    m1=[a for a,b in pairs];m2=[b for a,b in pairs]
    score={r['md5']:float(r['JACK']) for r in keys}
    pair_rows=[dict(positive=a,comparison=b,head_ratio=float(charts[a]['motion_heads'])/float(charts[b]['motion_heads']),
                    duration_ratio=float(charts[a]['motion_duration'])/float(charts[b]['motion_duration'])) for a,b in pairs]
    table(out/"short-pairs.tsv",list(pair_rows[0]),pair_rows)
    train_role,select_role,_=cohorts(data)
    raw_prediction={r["md5"]:float(r["JACK"]) for r in keys}
    selected=frozen["selected"]["length"]["id"]
    fit=json.loads((out/"fits"/("length-"+str(selected)+".json")).read_text())
    by_fold=fit["fold_coefficients"]
    import hashlib
    for md,r in train_role.items():
        fold=int(hashlib.sha256(("jackruns-sealed-v1/"+r["family"]).encode()).hexdigest(),16)%4
        coef=by_fold[fold]
        raw_prediction[md]=coef[0]*s[md]+sum(w*float(vectors[md][f]) for f,w in zip(FEATURES,coef[1:]))
    rng=np.random.default_rng(2026120404)
    intervals={}
    for role,members in (("train",train_role),("select",select_role)):
        jack_ids={r["md5"] for r in read(data/role/"labels.tsv") if r["axis"]=="JACK" and r["evidence"] in ("positive","primary")}
        fam=defaultdict(list)
        for md in sorted(jack_ids&members.keys()):
            rivals=[float(charts[md]["axis_"+k.lower().replace("-","")]) for k in AXES if k!="JACK"]
            edge=sorted(rivals)[-2]
            jp=np.floor(100*raw_prediction[md]+.5)/100
            original=float(charts[md]["axis_jack"])
            fam[members[md]["family"]].append(int(jp>=edge)-int(original>=edge))
        effects=np.array([np.mean(fam[f]) for f in sorted(fam)])
        sample=rng.choice(effects,(5000,len(effects))).mean(axis=1)
        intervals[role]={"families":len(fam),"mean":float(effects.mean()),
                         "family_bootstrap95":np.quantile(sample,[.025,.975]).tolist()}
    brief=dict(cpp_charts=len(keys),cpp_max_abs_raw=max_err,cpp_display_mismatch=0,jack_top2_difference=intervals,short_charts=len(positive),
               short_families=len(posfamilies),comparison_charts=len(m2),comparison_families=len(set(train[m]["family"] for m in m2)),
               source=summarize(labels),matched_positive_medians=describe(m1),matched_nonmention_medians=describe(m2),
               median_jack_change_for_short_mentions=float(np.median([score[k]-s[k] for k in m1])),
               median_jack_change_for_matched_nonmentions=float(np.median([score[k]-s[k] for k in m2])),
               source_sha256=sha(private/"radarlearn-20261204/jackruns/sources/train.tsv"),
               alternation_sha256=sha(run/"alternation/features.tsv"),
               pairs_sha256=sha(out/"short-pairs.tsv"),predictions_sha256=frozen["prediction_sha256"])
    write(out/"checks.json",brief)


def summarize(labels):
    return {k:len({r["md5"] for r in labels if r["kind"]==k}) for k in sorted({r["kind"] for r in labels})}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    p.add_argument("price",type=Path)
    a=p.parse_args()
    os.umask(0o077)
    check(a.private.resolve(),a.price.resolve())
