"""Does duration explain additional chart-level error on the 56 preregistered high-participation pairs?"""
import csv
import gzip
import hashlib
import json
import sys

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from audit import HERE, write
from duration import ACTIONS
sys.path.insert(0,str(HERE.parent / "research"))
from cohort import Cohort


def read(path):
    with gzip.open(path,"rt") as f:
        return list(csv.DictReader(f,delimiter="," if ".csv" in path.name else "\t"))


def features(ids):
    out=HERE/"results"
    peaks={(r["md5"],r["action"],float(r["window_s"])):float(r["max_rate_per_s"]) for r in read(out/"time-scales.tsv.gz")}
    runs={(r["md5"],r["action"]):r for r in read(out/"continuous.tsv.gz") if r["fraction"]=="0.7"}
    # Preserve both possible assignments. Within a layout either hand may limit the phrase.
    groups=[(a,) for a in ACTIONS[:6]]+[ACTIONS[6:8],ACTIONS[8:10]]
    short=[];duration=[]
    for k in ids:
        a=[];b=[]
        for group in groups:
            def peak(w):
                return max(peaks.get((k,j,w),0.) for j in group)
            a.append(np.log1p(peak(4)))
            b.extend(np.log1p(peak(w)) for w in (.5,6,30,90))
            b.extend(np.log1p(max(float(runs[k,j][i]) for j in group)) for i in ("longest_s","total_above_s"))
        b.extend(float((k,ACTIONS[0],w) in peaks) for w in (30,90))
        short.append(a);duration.append(a+b)
    return np.array(short),np.array(duration)


def compare(base, truth, fold, variants, probability=False):
    report={};samples={}
    for name,x in variants.items():
        pred=base.copy()
        for split in np.unique(fold):
            valid=fold==split
            if name=="prior": continue
            if name=="mean_residual":
                pred[valid]+=(truth-base)[~valid].mean()
            else:
                model=make_pipeline(StandardScaler(),Ridge(alpha=64.))
                model.fit(x[~valid],(truth-base)[~valid])
                pred[valid]+=model.predict(x[valid])
        if probability: pred=np.clip(pred,0.,1.)
        error=abs(pred-truth)
        report[name]={"mae":round(float(error.mean()),5),"median":round(float(np.median(error)),5),
                      "p90":round(float(np.quantile(error,.9)),5)}
        if not probability:
            report[name]["within_user_tolerance"]=int((np.round(error,6)<np.where(truth>=25,.2,.3)).sum())
        samples[name]=pred
    return report,samples


def run():
    corpus=Cohort()
    with (HERE/"results/sample.tsv").open() as f:
        selected={r["md5"] for r in csv.DictReader(f,delimiter="\t") if "1000player_" in r["reason"] and r["verified"]=="1"}
    ids=sorted(selected)
    idx=np.array([corpus.keys.index(k) for k in ids])
    fold=np.array([int(hashlib.sha256(s.encode()).hexdigest()[:8],16)%5 for s in corpus.family[idx]])
    obs={(r["md5"],r["lamp"]):r for r in read(HERE.parent/"research/results/player-chart-check.csv.gz")}
    support={r["md5"]:r for r in read(HERE.parent/"risk/results/chart-support.tsv.gz")}
    short,all_time=features(ids)
    report={};details=[]
    for lamp,col in (("hard",11),("easy",12)):
        for target in ("observed_clear_fraction","official_stars"):
            if target=="official_stars":
                ok=np.array([bool(support[k]["walkure_"+lamp]) and 3<=float(support[k]["walkure_"+lamp])<=26 for k in ids])
                truth=np.array([float(support[k]["walkure_"+lamp]) for k in np.array(ids)[ok]])
                base=corpus.base[idx[ok],col]
            else:
                ok=np.array([(k,lamp) in obs and int(obs[k,lamp]["records"])>0 for k in ids])
                saved=[obs[k,lamp] for k in np.array(ids)[ok]]
                truth=np.array([float(s["observed_successes"])/int(s["records"]) for s in saved])
                base=np.array([float(s["chart_expected"])/int(s["records"]) for s in saved])
                assert all(int(s["fold"])==v for s,v in zip(saved,fold[ok]))
            variants={"prior":None,"mean_residual":None,"four_seconds":short[ok],"multi_duration":all_time[ok]}
            result,pred=compare(base,truth,fold[ok],variants,target=="observed_clear_fraction")
            report[lamp+"_"+target]={"charts":int(ok.sum()),"fold_charts":np.bincount(fold[ok],minlength=5).tolist(),"metrics":result}
            if target=="observed_clear_fraction":
                report[lamp+"_"+target]["records"]=sum(int(s["records"]) for s in saved)
            for j,k in enumerate(np.array(ids)[ok]):
                details.append([k,lamp,target,int(fold[ok][j]),round(float(truth[j]),6),
                                *[round(float(pred[v][j]),6) for v in variants]])
    (HERE/"results/player-validation.json").write_text(json.dumps(report,indent=2)+"\n")
    write(HERE/"results/player-validation.tsv.gz",
          ["md5","lamp","target","family_fold","observed","prior","mean_residual","four_seconds","multi_duration"], details)


if __name__=="__main__":run()
