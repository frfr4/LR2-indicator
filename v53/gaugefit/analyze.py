"""Compare completed family-fold predictions without opening outside labels."""
from __future__ import annotations

import argparse
import csv
import io
import json
from pathlib import Path

import numpy as np

from train import HERE, atomic, dump, evaluate, load_development, sha


def read_result(name, repeat, private):
    path = HERE / "results" / f"{name}_split{repeat}.json"
    result = json.loads(path.read_text())
    checkpoint = private / result["digest"] / "oof.npz"
    assert sha(checkpoint) == result["prediction_sha256"]
    with np.load(checkpoint, allow_pickle=False) as a:
        keys, pred = a["md"], a["pred"]
    return result, keys, pred


def errors(pred, truth):
    cent = lambda x: np.copysign(np.floor(np.abs(x)*100+.5), x)
    e = (cent(pred)-cent(truth))/100
    return np.column_stack((e, e[:,1]-e[:,0]))


def paired_uncertainty(base, candidate, truth, family):
    # Average repeated absolute-error changes within chart before resampling.
    # A second family partition does not double the independent sample size.
    b = np.stack([np.abs(errors(v, truth)) for v in base])
    a = np.stack([np.abs(errors(v, truth)) for v in candidate])
    delta = np.mean(a-b, axis=0)
    out = {}
    for j, label in enumerate(("easy", "hard", "gap")):
        use = np.isfinite(delta[:,j])
        groups, idx, count = np.unique(family[use], return_inverse=True, return_counts=True)
        totals = np.bincount(idx, weights=delta[use,j])
        rng = np.random.default_rng(531205)
        draw = rng.integers(0,len(groups),size=(2000,len(groups)))
        means = totals[draw].sum(1)/count[draw].sum(1)
        ci = np.quantile(means,[.025,.975])
        family_changes = totals/count
        out[label] = dict(mean_delta=float(delta[use,j].mean()),
                          family_bootstrap_95pct=ci.tolist(), families=len(groups),
                          charts=int(use.sum()), improved_families=int(np.sum(family_changes<0)),
                          worsened_families=int(np.sum(family_changes>0)),
                          unchanged_families=int(np.sum(family_changes==0)))
    return out


def gate(candidate, baseline):
    checks = {}
    for name in ("easy","hard","gap"):
        checks[f"mean_{name}_mae_lower"] = bool(np.mean([r[name]["mae"] for r in candidate]) <
                                                  np.mean([r[name]["mae"] for r in baseline]))
    checks["total_strict_hits_not_lower"] = bool(
        sum(r[g]["strict"] for r in candidate for g in ("easy","hard")) >=
        sum(r[g]["strict"] for r in baseline for g in ("easy","hard")))
    for repeat,(a,b) in enumerate(zip(candidate,baseline)):
        checks[f"split{repeat}_joint_loss_lower"] = a["joint_loss"] < b["joint_loss"]
        for g in ("easy","hard"):
            checks[f"split{repeat}_{g}_p90_not_materially_worse"] = a[g]["p90"] <= b[g]["p90"]+.0200000001
    return dict(passed=bool(all(checks.values())), checks=checks,
                mean_joint_loss=float(np.mean([a["joint_loss"] for a in candidate])))


def band_rows(name, repeat, pred, truth, d):
    e = errors(pred,truth)
    rows=[]
    edges=[("below1",-np.inf,1), ("1to3",1,3), ("3to5",3,5),
           ("5to15",5,15), ("15to23",15,23), ("23to25",23,25),
           ("25to26",25,26), ("26to28",26,28.0000001), ("above28",28.0000001,np.inf)]
    for j,label in enumerate(("easy","hard","gap")):
        y=truth[:,min(j,1)]
        groups=[(tag,(y>=lo)&(y<hi)) for tag,lo,hi in edges]
        groups.extend([("low_recovery_ge30pct",d["low_rec_pct"]>=30),
                       ("jack_highest",np.argmax(d["radar"],axis=1)==3)])
        for tag,t in groups:
            use=t&np.isfinite(e[:,j])
            if not use.any():
                rows.append([name,repeat,label,tag,0,0,"NA","NA","NA","NA"])
                continue
            a=np.abs(e[use,j]); strict="NA"; eligible="NA"
            if j<2:
                el=truth[use,j]<=28
                strict=int(np.sum((np.rint(a*100)<np.where(truth[use,j]<25,30,20))&el))
                eligible=int(el.sum())
            rows.append([name,repeat,label,tag,int(use.sum()),len(set(d["family"][use])),
                         float(a.mean()),float(np.quantile(a,.9)),strict,eligible])
    return rows


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("dataset",type=Path)
    cli.add_argument("private",type=Path)
    cli.add_argument("--names",nargs="+",required=True)
    cli.add_argument("--splits",nargs="+",type=int,choices=(0,1),default=[0])
    cli.add_argument("--tag",required=True)
    cli.add_argument("--decide",action="store_true")
    a=cli.parse_args()
    d=load_development(a.dataset/"development.npz")
    if a.decide and a.splits != [0,1]:
        raise ValueError("Both prespecified splits are needed for a selection decision")
    observed={}; band=[]; metrics={}
    for name in ["S",*a.names]:
        observed[name]=[]; metrics[name]=[]
        for repeat in a.splits:
            r,keys,p=read_result(name,repeat,a.private)
            assert np.array_equal(keys,d["md"])
            m=evaluate(p,d["Y"],d["family"])
            assert m==r["metrics"]
            observed[name].append(p);metrics[name].append(m)
            band.extend(band_rows(name,repeat,p,d["Y"],d))
    summary={}
    for name in a.names:
        s=dict(metrics=metrics[name],
               uncertainty=paired_uncertainty(observed["S"],observed[name],d["Y"],d["family"]))
        if a.splits==[0,1]:s["development_gate"]=gate(metrics[name],metrics["S"])
        summary[name]=s
    result=dict(splits=a.splits,baseline=metrics["S"],candidates=summary,
                independent_development_charts=2027,independent_development_families=1396,
                public_easy=991,public_hard=981,strict_hard_eligible=980,
                bootstrap="2000 paired family resamples, repeated split errors averaged within chart; conditional on completed fitted models",
                outside_opened=False,new_fits=0)
    if a.decide:
        passing=[name for name in a.names if summary[name]["development_gate"]["passed"]]
        chosen=min(passing,key=lambda name:summary[name]["development_gate"]["mean_joint_loss"]) if passing else None
        result["selection"]=dict(selected=chosen,passing=passing,
                                 rule_sha256=sha(HERE/"protocol.json"),
                                 model_result_sha256={name:[sha(HERE/"results"/f"{name}_split{k}.json") for k in a.splits]
                                                       for name in a.names})
    dump(HERE/"results"/f"{a.tag}.json",result)
    stream=io.StringIO()
    csv.writer(stream,delimiter="\t",lineterminator="\n").writerows([
        ["model","split","gauge","band","charts","families","mae","p90","strict_hits","strict_eligible"],*band])
    atomic(HERE/"results"/f"{a.tag}-bands.tsv",stream.getvalue().encode())
    compact={name:dict(mean_mae=[float(np.mean([m[g]["mae"] for m in metrics[name]])) for g in ("easy","hard","gap")],
                       strict=[sum(m[g]["strict"] for m in metrics[name]) for g in ("easy","hard")],
                       gate=summary[name].get("development_gate")) for name in a.names}
    print(json.dumps(compact,ensure_ascii=False))


if __name__=="__main__":
    main()
