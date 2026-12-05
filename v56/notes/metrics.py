"""Fit four nonnegative physical-feature models to historical primary relations.

The response is a chart-level ordering constraint, not an absolute NOTES target.
Unchanged axes provide fixed comparison coordinates in the loss only. They are
not features, runtime inputs, subtracted scores, or a final sorting operation.
"""
import argparse
from collections import Counter,defaultdict
import gzip
import hashlib
import json
import os
from pathlib import Path
import time

os.environ.setdefault("OPENBLAS_NUM_THREADS","1")
os.environ.setdefault("OMP_NUM_THREADS","1")
import numpy as np
from scipy.optimize import minimize
from contracts import finite_array, require_ids, require_primary, require_family_folds

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
AXES=("NOTES","TECH","DELAY","JACK","CHORD","SCRATCH")
COLS=(0,1,2,3,4,6)
CHANNELS=("fresh_two","fresh_wide","single_follower","repeated_js","repeated_hs",
          "changing_grip","width_change","sustained_change","hand_chord_fresh",
          "hand_exchange","finger_neighbor","retained_pivot")
STATS=("peak_025","peak_1","root_work","peak_4","root_sustained_work")


def sha(raw):return hashlib.sha256(raw).hexdigest()


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    tmp.replace(path)


def read_jsonl(path):
    return [json.loads(line) for line in gzip.open(path,"rt")]


def pooled(rows):
    groups=defaultdict(list)
    for r in rows:groups[r["id"]].append(r)
    out={}
    for md,r in groups.items():
        if {x["device"] for x in r}!={"keyboard","controller"} or len(r)!=2:
            raise ValueError("Expected exactly two source-layout hardware observations")
        if any(x["layout"]!="1234567" or x["rate"]!=1. for x in r):
            raise ValueError("Expected original source layout and unit speed")
        out[md]=np.mean(finite_array("two-device features",[x["features"] for x in r],(2,64),nonnegative=True),axis=0)
    return out


def primary_mask(rows):
    return require_primary(np.array([[name in r["primary"] for name in AXES] for r in rows],bool),len(rows))


def metrics(scores,primary,families):
    # Historical comparison convention; not an independently calibrated truth.
    scores=finite_array("metric scores",scores,(len(primary),8),nonnegative=True)
    primary=require_primary(primary,len(scores))
    if np.asarray(families).shape!=(len(scores),):raise ValueError("Metric family rows differ")
    skill=scores[:,COLS]
    winner=skill.argmax(1)
    hit=primary[np.arange(len(primary)),winner]
    strong=np.all((skill>=.8*skill.max(1)[:,None]-1.e-9)|~primary,axis=1)
    best_primary=np.max(np.where(primary,skill,-np.inf),axis=1)
    best_other=np.max(np.where(~primary,skill,-np.inf),axis=1)
    regret=np.maximum(0.,best_other-best_primary)/np.maximum(1.,best_primary)
    counts=Counter(families)
    weight=np.array([1./counts[f] for f in families]);weight/=weight.sum()
    return {"charts":len(scores),"families":len(counts),"winner_agreement":int(hit.sum()),
            "all_declared_primary_within80":int(strong.sum()),
            "normalized_order_regret_mean":float(weight@regret),
            "normalized_order_regret_p90":float(np.quantile(regret,.9)),
            "normalized_order_regret_max":float(regret.max())},hit


def group_masks(rows,metadata):
    n=len(rows);primary=primary_mask(rows)
    groups={"all":np.ones(n,bool),"single_primary":primary.sum(1)==1,"multiple_primary":primary.sum(1)>1}
    for i,name in enumerate(AXES):groups["primary_"+name]=primary[:,i]
    known=np.zeros(n,bool)
    for table,records in metadata.items():
        levels={r.get("md5",""):r.get("level") for r in records}
        bounds=((1,8),(9,16),(17,25)) if table=="insane" else ((0,4),(5,8),(9,12))
        for band,(low,high) in zip(("low","middle","high"),bounds):
            def inside(r):
                try:level=int(levels.get(r["md5"]))
                except (ValueError,TypeError):return False
                return low<=level<=high
            groups[table+"_"+band]=np.array([inside(r) for r in rows])
            known|=groups[table+"_"+band]
    groups["source_band_unknown"]=~known
    return groups


def evaluate(scores,rows,groups):
    primary=primary_mask(rows);families=np.array([r["family"] for r in rows])
    report={}
    for group,use in groups.items():
        report[group]=metrics(scores[use],primary[use],families[use])[0] if use.any() else {
            "charts":0,"families":0,"status":"unvalidated_empty_stratum"}
    return report


def predictions(base,notes):
    base=finite_array("prediction baseline",base,(len(notes),8),nonnegative=True)
    notes=finite_array("prediction raw NOTES",notes,(len(base),),nonnegative=True)
    out=base.copy();out[:,0]=np.floor(notes*100.+.5)/100.
    finite_array("prediction displayed scores",out,base.shape,nonnegative=True)
    return out


def gates(base_report,candidate_report,base_hits,hits):
    failures=[]
    if np.any(base_hits&~hits):failures.append({"gate":"no_new_historical_failures","count":int((base_hits&~hits).sum())})
    for group,base in base_report.items():
        if not base["charts"]:continue
        new=candidate_report[group]
        for field in ("winner_agreement","all_declared_primary_within80"):
            if new[field]<base[field]:failures.append({"group":group,"metric":field,"baseline":base[field],"candidate":new[field]})
        for field in ("normalized_order_regret_mean","normalized_order_regret_p90","normalized_order_regret_max"):
            if new[field]>base[field]+1.e-9:failures.append({"group":group,"metric":field,"baseline":base[field],"candidate":new[field]})
    return failures

