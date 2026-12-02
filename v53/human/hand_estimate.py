"""Test recovery of fixed-hand peak load from existing 365-column summaries, without a corpus replay."""
import argparse
import csv
import gzip
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"research"))
from cohort import Cohort


def predictors(m):
    key=m[:,22] # busiest quarter-aligned 4 s window, heads/s
    denom=np.maximum(.25,key)
    motion=m[:,21:93].reshape(-1,12,6)
    human=np.expm1(m[:,285:].reshape(-1,8,10))
    f=[np.log1p(key)]
    for channel in (0,1,2,3,4,5):
        for period in (1,2,4):
            f.append(np.log1p(motion[:,channel,period]/denom))
    # Stored per-hand motor measures already use whole-chart centre assignments.
    for axis in (1,3,5): # TECH, JACK and STAMINA in export detail order
        for period in (1,2,5,6):
            f.append(np.log1p(human[:,axis,period]/denom))
    return np.column_stack(f),denom


def read_truth(path):
    actual={}
    handle = gzip.open(path,"rt",encoding="utf8",newline="") if path.suffix==".gz" else path.open(encoding="utf8",newline="")
    with handle:
        for r in csv.DictReader(handle,delimiter="\t"):
            if r["window_s"]=="4" and r["measure"]=="key_heads":
                d=actual.setdefault(r["md5"],{})
                key=(r["center_key_hand"],r["observed_hand"])
                if key in d:raise ValueError("duplicate chart/hand")
                d[key]=int(r["count"])/4.
    targets={}
    for md,rows in actual.items():
        if len(rows)!=4:raise ValueError("missing centre/side combination")
        lower,upper=sorted(max(rows[center,h] for h in ("left","right")) for center in ("left","right"))
        targets[md]=[lower,upper]
    return targets


def metrics(y,p):
    ae=np.abs(p-y)
    return dict(charts=len(y),mae=np.round(ae.mean(axis=0),4).tolist(),
                median_abs=np.round(np.median(ae,axis=0),4).tolist(),
                p90_abs=np.round(np.quantile(ae,.9,axis=0),4).tolist())


def run(trace,out,exporter=None,extra_trace=None):
    out.mkdir(exist_ok=True,parents=True)
    c=Cohort()
    truth=read_truth(trace)
    x,denom=predictors(c.motion)
    y=np.array([truth.get(md,[np.nan,np.nan]) for md in c.keys])
    observed=np.isfinite(y[:,0])
    fit=observed & (c.split=="development")
    est=make_pipeline(StandardScaler(),Ridge(alpha=10.))
    est.fit(x[fit],y[fit]/denom[fit,None])
    p=np.sort(np.maximum(0.,est.predict(x))*denom[:,None],axis=1)
    half=np.repeat((.5*c.motion[:,22])[:,None],2,axis=1)
    onset=np.repeat(c.motion[:,28,None],2,axis=1)
    report={}
    for name in ("development","holdout","reserved"):
        mask=observed & (c.split==name)
        if not mask.any():continue
        report[name]=dict(families=len(set(c.family[mask])),estimated=metrics(y[mask],p[mask]),
                          half_key_heads=metrics(y[mask],half[mask]),sum_of_busier_hand_at_each_onset=metrics(y[mask],onset[mask]))
    if extra_trace:
        extra=read_truth(extra_trace)
        training_families=set(c.family[fit])
        unseen=np.array([md in extra and md not in truth and family not in training_families
                         for md,family in zip(c.keys,c.family)])
        if unseen.any():
            actual=np.array([extra[md] for md,keep in zip(c.keys,unseen) if keep])
            report["extra_uncached_families"]=dict(estimated=metrics(actual,p[unseen]),
                half_key_heads=metrics(actual,half[unseen]),sum_of_busier_hand_at_each_onset=metrics(actual,onset[unseen]))
    if exporter:
        from controls import body
        from profile import new_chart
        examples={}
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/"motion.bms"
            for name,sequence,actual in (("one_hand",[1,2,4,2],10.),("alternating",[1,16,2,16],5.)):
                path.write_bytes(body(sequence,[12]))
                _,m=new_chart(path,exporter)
                features,d=predictors(m)
                predicted=np.sort(np.maximum(0.,est.predict(features))*d[:,None],axis=1)[0]
                examples[name]=dict(measured_per_s=actual,estimated_per_s=predicted.round(4).tolist())
        report["matched_synthetic"]=examples
    report["channel_units"]="key heads per second in the busiest four-second window"
    report["target_order"]=["lower_across_two_fixed_centre_assignments","upper_across_two_fixed_centre_assignments"]
    with (out/"hand-estimate-validation.json").open("w") as f:json.dump(report,f,indent=2);f.write("\n")
    with (out/"hand-estimates.tsv").open("w",newline="",encoding="utf8") as f:
        w=csv.writer(f,delimiter="\t",lineterminator="\n")
        w.writerow(["md5","split","estimated_lower_per_s","estimated_upper_per_s","measured_lower_per_s","measured_upper_per_s"])
        for md,split,r,actual in zip(c.keys,c.split,p,y):
            w.writerow([md,split,*np.round(r,4),*[format(v,".4f") if np.isfinite(v) else "" for v in actual]])


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("trace",type=Path);cli.add_argument("out",type=Path)
    cli.add_argument("--exporter",type=Path)
    cli.add_argument("--extra-trace",type=Path)
    a=cli.parse_args();run(a.trace,a.out,a.exporter,a.extra_trace)
