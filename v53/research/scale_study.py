"""Fit a continuous physical-load trial and audit it separately from the Windows candidate.

Walkure has lamp-specific chart stars. The player's recommendation probability
also depends on ability, and cannot supply a universal chart-level target.
"""
import argparse
import csv
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.stats import spearmanr
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from cohort import PRIMARY, REPO, Cohort, archive_rows, keyed
from player_check import official_entries


def quantiles(v):
    return np.quantile(v,[0,.10,.25,.5,.75,.90,1]).round(2).tolist() if len(v) else [""]*7


def trial(c, base, truth):
    # Prior v52 held-out families, including their variants, cannot fit the trial
    # or its difficulty-to-radar reference. Retain the original 31-grade test separately.
    fit=(c.split=="development") & np.isfinite(truth) & (truth>=3) & (truth<=26)
    nodes=[]; levels=[]; counts=[]
    for grade in range(3,26):
        take=fit & (truth>=grade) & ((truth<grade+1) if grade<25 else (truth<=26))
        if np.any(take):
            nodes.append(np.median(truth[take]));levels.append(np.median(base[take]));counts.append(take.sum())
    iso=IsotonicRegression().fit_transform(nodes,levels,sample_weight=counts)
    curve=PchipInterpolator(nodes,iso)
    def ruler(v):
        # Continue the adjacent empirical slope; don't invent a target or clip at 26.
        clipped=np.clip(v,nodes[0],nodes[-1]);y=curve(clipped)
        return y + (v-clipped)*np.where(v<nodes[0],(iso[1]-iso[0])/(nodes[1]-nodes[0]),
                                          (iso[-1]-iso[-2])/(nodes[-1]-nodes[-2]))
    # Predict a correction from absolute event loads. Metadata is used only for training/validation.
    m=c.motion
    indices=[19,20,22,23,25,28,29,34,35,40,41,46,47,58,59,64,70,76,82,88,107,108,110,116]
    features=np.column_stack([np.log1p(np.maximum(0,m[:,indices])),np.log1p(base)])
    norm=StandardScaler().fit(features[fit]);x=norm.transform(features)
    model=Ridge(alpha=200.).fit(x[fit],ruler(truth[fit])-base[fit])
    adjustment=model.predict(x)
    # Unknown difficulty must never select a branch in the estimator. Taper only
    # outside the peak domain observed in training; retain the extreme upper tail.
    lo,hi=min(base[fit]),max(base[fit]);width=max(1.,(hi-lo)*.15)
    outside=np.maximum(0,np.maximum(lo-base,base-hi))
    proposed=np.maximum(0.,base+np.exp(-(outside/width)**2)*adjustment)
    return proposed,ruler,fit,list(zip(nodes,iso,counts))


def main(out, entries, charts):
    c=Cohort();off=official_entries(entries)
    data=keyed(charts.read_text().splitlines())
    assert set(data)==set(c.keys)
    score=np.array([data[k][:8] for k in c.keys],float)
    base=score.max(1);main=score[:,PRIMARY].max(1)
    hard=np.array([off.get(k,{}).get("clearDifficultyStarRatings",{}).get("hard") for k in c.keys],float)
    easy=np.array([off.get(k,{}).get("clearDifficultyStarRatings",{}).get("easy") for k in c.keys],float)
    record=keyed((REPO/"v43/clear-v43.tsv").read_text().splitlines())
    record_hard=np.array([float(record[k][3])/100 if k in record else np.nan for k in c.keys])
    # Score estimates in the table are fields 11=HARD, 12=EASY. Source missingness is kept.
    sources={"Walkure HARD":hard,"Walkure EASY":easy,"chart HARD":c.base[:,11],
             "chart EASY":c.base[:,12],"record-based HARD":record_hard}
    official=np.isfinite(hard)
    assert official.sum()==1236 and np.all([hard[i]==float(c.reference[k]["hard"]) for i,k in enumerate(c.keys) if k in c.reference])
    proposed,ruler,fit,knots=trial(c,base,hard)
    # The trial is a common magnitude adjustment. It is only a diagnostic and is not installed.
    trial_main=main*np.divide(proposed,base,out=np.zeros_like(base),where=base>0)
    old_test=np.array([c.reference.get(k,{}).get("group")=="held-out" for k in c.keys])
    masks={"all":np.ones(len(c.keys),bool),"previously held-out":old_test}
    with (out/"scale-bands.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.writer(f);w.writerow(["sample","reference","lower_inclusive","upper_exclusive","model","axes","n","min","p10","p25","median","p75","p90","max"])
        for subset,sel in masks.items():
            for source,level in sources.items():
                for g in range(3,27):
                    mask=sel&(level>=g)&(level<g+1)
                    for label,v,axis in [("v53B",base,8),("v53B",main,6),("scale trial",proposed,8),("scale trial",trial_main,6)]:
                        w.writerow([subset,source,g,g+1,label,axis,int(mask.sum()),*quantiles(v[mask])])
    with (out/"scale-trial.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.writer(f);w.writerow(["sample","model","n","rank_correlation","median_abs_radar_residual","mean_abs_radar_residual","p90_abs_radar_residual","hits_3_to_5","n_3_to_5","ge600_15_to_16","n_15_to_16","hits_23_to_24","n_23_to_24"])
        for subset,sel in {**masks,"fit":fit}.items():
            take=sel&(hard>=3)&(hard<=26)
            low=sel&(hard>=3)&(hard<=5); mid=sel&(hard>=15)&(hard<=16); high=sel&(hard>=23)&(hard<=24)
            for name,v in (("v53B",base),("scale trial",proposed)):
                error=abs(v[take]-ruler(hard[take]))
                w.writerow([subset,name,int(take.sum()),round(float(spearmanr(hard[take],v[take]).statistic),5),
                    *np.round([np.median(error),error.mean(),np.quantile(error,.9)],2),
                    int(np.sum(low&(v>=100)&(v<=200))),int(low.sum()),int(np.sum(mid&(v>=600))),int(mid.sum()),
                    int(np.sum(high&(v>=700)&(v<=800))),int(high.sum())])
    with (out/"scale-charts.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.writer(f);w.writerow(["md5","title","v52_split","fit","walkure_hard","walkure_easy","chart_hard","record_hard","peak6","peak8","empirical_reference","signed_v53B_residual","trial_peak","signed_trial_residual"])
        order=np.flatnonzero((hard>=3)&(hard<=26));order=order[np.argsort(-abs(base[order]-ruler(hard[order])))]
        for i in order:
            center=float(ruler(hard[i]))
            w.writerow([c.keys[i],c.titles[i],c.reference[c.keys[i]]["group"],int(fit[i]),hard[i],easy[i],c.base[i,11],record_hard[i],main[i],base[i],
                        *np.round([center,base[i]-center,proposed[i],proposed[i]-center],2)])
    tiers=archive_rows("tiers.tsv");tiers.update(keyed((REPO/"v49/tier-updates.tsv").read_text().splitlines()))
    with (out/"stella-upper.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.writer(f);w.writerow(["md5","title","Stella","v53B_peak6","v53B_peak8","trial_peak8"])
        for i,k in enumerate(c.keys):
            g=int(tiers.get(k,[-1])[0])
            if g in (57,58):w.writerow([k,c.titles[i],g-46,main[i],base[i],round(proposed[i],2)])
    with (out/"scale-reference.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.writer(f);w.writerow(["walkure_hard_median","development_radar_median_isotonic","n"]);w.writerows(knots)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("out","entries","charts"):p.add_argument(arg,type=Path)
    args=p.parse_args();args.out.mkdir(parents=True,exist_ok=True);main(args.out,args.entries,args.charts)
