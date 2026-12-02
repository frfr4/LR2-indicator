"""Chart-only calibration with separate official-star, radar-scale and player-outcome checks."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.special import expit
from sklearn.ensemble import GradientBoostingRegressor

from audit import Data, reference, summary
from input_tables import R, write_rows
from demand import actions
from observed import observations, outcomes, GRID
from player_check import official_entries, latent, checked, MAPPING

GAUGE = ("easy_gain_per_head","hard_poor_loss","hard_poor_budget","easy_repay_four",
         "recovery_heads","easy_peak_burst_final","hard_peak_burst_min","easy_late_burst_final",
         "easy_early_burst_final","easy_vs_default","hard_vs_default","easy_tail_relief",
         "hard_tail_relief","ending_loss","great_ms","good_ms","easy_capacity","hard_capacity")


def design(d,variant):
    c=d.c
    labels,_,keyboard,platter=actions(c.motion)
    parts=[c.base[:,[11,12]],d.peak[:,None]]
    names=["chart_hard","chart_easy","existing_peak"]
    if variant in ("hand","combined"):
        parts.extend((np.log1p(keyboard),np.log1p(platter[:,[labels.index("scratch_and_keys_4s")]])))
        names.extend([*labels,"platter_and_keys_4s"])
    if variant in ("gauge","combined"):
        cols=np.column_stack([d.g(k) for k in GAUGE])
        # Fraction of remaining recoverable loss for four misses and simultaneous
        # hand workload during a repayment interval. Distinguish the two gauges.
        cols=np.column_stack((cols,d.g("total")/d.g("default_total"),
            d.g("recovery_heads")*d.g("easy_gain_per_head")/19.2,
            d.g("easy_repay_four")/np.maximum(1.,d.g("heads"))))
        names.extend([*GAUGE,"total_fraction","four_misses_recoverable_suffix","repayment_fraction"])
        parts.append(np.sign(cols)*np.log1p(abs(cols)))
    return np.column_stack(parts),names


def tree(x, target,mask,weight):
    model=GradientBoostingRegressor(loss="huber",alpha=.85,n_estimators=100,learning_rate=.055,max_depth=2,
                                    min_samples_leaf=12,random_state=53)
    model.fit(x[mask],target[mask],sample_weight=weight[mask])
    return model


def raw(d,x,train):
    weight=np.sqrt(np.minimum(d.s("observed_players")+1,1000)/1000)
    train=train & ~d.caution
    result={}
    for gauge,j in (("easy",12),("hard",11)):
        known=d.s("walkure_"+gauge)
        fit=train & np.isfinite(known)&(known>=0)&(known<=28)
        old=d.c.base[:,j]
        residual=tree(x,known-old,fit,weight).predict(x)
        result[gauge]=old+residual
    fit=train&d.range
    # Two independent routes must agree on a direction: direct peak residual and
    # the reference position corresponding to the chart-only HARD estimate.
    delta=tree(x,d.expected-d.peak,fit,weight).predict(x)
    indirect=reference(result["hard"])-d.peak
    # Reference is an interpolation for grades 3..26. Never extrapolate a
    # correction to multi-thousand-point charts via a saturated tree.
    low,high=np.quantile(d.peak[fit],[0,1])
    width=max(1.,.15*(high-low))
    outside=np.maximum(0.,np.maximum(low-d.peak,d.peak-high))
    confidence=np.maximum(0.,1.-outside/width)
    consensus=np.where(delta*indirect>0.,np.sign(delta)*np.minimum(abs(delta),abs(indirect)),0.)
    result["radar_delta"]=consensus*confidence
    return result


def grade_metrics(old,new,truth,mask):
    mask=mask&np.isfinite(truth)
    a=abs(np.rint(100*old[mask])-np.rint(100*truth[mask]))/100
    b=abs(np.rint(100*new[mask])-np.rint(100*truth[mask]))/100
    tol=np.where(truth[mask]>=25,.2,.3)
    def measure(v):
        return dict(n=len(v),mean=round(float(v.mean()),4),median=round(float(np.median(v)),4),
                    p90=round(float(np.quantile(v,.9)),4),within=int((v<tol).sum()))
    return dict(baseline=measure(a),trial=measure(b))


def radar_metrics(d,p,mask):
    mask=mask & d.high
    q=summary(mask,p-d.expected)
    for tag,lo,hi,start,end in (("low",3,5,100,200),("high",23,24,700,800)):
        m=mask&(d.official>=lo)&(d.official<=hi)
        q[tag+"_hits"]=int(((p[m]>=start)&(p[m]<=end)).sum())
        q[tag+"_n"]=int(m.sum())
    return q


def brier(p,count,passed):
    n=count.sum(1);good=n>0
    loss=(passed*(1-p)**2+(count-passed)*p*p).sum(1)
    return dict(records=int(n.sum()),charts=int(good.sum()),per_record=round(float(loss.sum()/n.sum()),6),
                per_chart=round(float(np.mean(loss[good]/n[good])),6))


def update_peak(d,delta,threshold):
    return d.peak+np.sign(delta)*np.maximum(0.,abs(delta)-threshold)


def run(args):
    d=Data();c=d.c
    dev=c.split=="development"
    official_test=np.array([c.reference.get(k,{}).get("group")=="held-out" for k in c.keys])
    folds=np.array([int(hashlib.sha256(f.encode()).hexdigest()[:8],16)%5 for f in c.family])
    variants=("baseline_inputs","hand","gauge","combined")
    oof={};models={}
    report={"development_oof":{},"frozen_comparisons":{}}
    for v in variants:
        x,_=design(d,v)
        cv={k:np.full(len(x),np.nan) for k in ("hard","easy","radar_delta")}
        for fold in range(5):
            test=dev&(folds==fold);r=raw(d,x,dev&~test)
            for k in cv:cv[k][test]=r[k][test]
        oof[v]=cv;models[v]=raw(d,x,dev)
        report["development_oof"][v]={}
        for g,j in (("hard",11),("easy",12)):
            truth=d.s("walkure_"+g)
            report["development_oof"][v][g]=grade_metrics(c.base[:,j],cv[g],truth,dev&d.pop&(truth>=3)&(truth<=26)&~d.caution)
    saved=radar_metrics(d,d.peak,dev)
    trials={};eligible=[]
    for v in variants:
        for t in (0.,15.,35.,50.):
            p=update_peak(d,oof[v]["radar_delta"],t)
            trial=radar_metrics(d,p,dev);trials[v+"/"+str(t)]=trial
            if (trial["beyond_100"]<saved["beyond_100"] and trial["p90_absolute"]<saved["p90_absolute"] and
                trial["median_absolute"]<=saved["median_absolute"] and trial["low_hits"]>=saved["low_hits"] and trial["high_hits"]>=saved["high_hits"]):
                eligible.append((trial["beyond_100"],trial["p90_absolute"],v,t))
    report["radar_selection"]={"base":saved,"trials":trials,"eligible":eligible}
    selected=min(eligible) if eligible else None
    # Report the predeclared combined 15-point safety margin even when it fails selection.
    v,t=(selected[2],selected[3]) if selected else ("combined",15.)
    p=update_peak(d,models[v]["radar_delta"],t)
    report["radar_selection"].update(selected=[v,t] if selected else None,reported_candidate=[v,t])
    for name,mask in (("previous_holdout",official_test),("all",np.ones(len(dev),bool))):
        report["frozen_comparisons"][name]={"peak_base":radar_metrics(d,d.peak,mask),"peak_trial":radar_metrics(d,p,mask)}
        for variant in variants:
            by={}
            for g,j in (("hard",11),("easy",12)):
                truth=d.s("walkure_"+g)
                by[g]=grade_metrics(c.base[:,j],models[variant][g],truth,mask&d.pop&(truth>=3)&(truth<=26)&~d.caution)
            report["frozen_comparisons"][name][variant]=by
    off=official_entries(args.entries);mapping=np.array(json.loads(checked(args.mapping,MAPPING)))
    obs=observations(args.observations,c);report["player_records"]={}
    for g,j in (("hard",11),("easy",12)):
        (_,held),slope,_=outcomes(c,off,obs,g);count,passed,_=held
        res={}
        for name,s in {"v53B":c.base[:,j],**{v:models[v][g] for v in variants}}.items():
            prob=expit(slope*(GRID[None,:]-latent(s,mapping)[:,None]))
            res[name]=brier(prob,count,passed)
        report["player_records"][g]=res
    write_rows(args.out/"calibration-trial.tsv.gz",["md5","peak_B","peak_trial","easy_B","easy_trial","hard_B","hard_trial"],
               ([k,*np.round([d.peak[i],p[i],c.base[i,12],models["combined"]["easy"][i],c.base[i,11],models["combined"]["hard"][i]],5)] for i,k in enumerate(c.keys)))
    (args.out/"calibration.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("entries","mapping","observations","out"):p.add_argument(name,type=Path)
    run(p.parse_args())
