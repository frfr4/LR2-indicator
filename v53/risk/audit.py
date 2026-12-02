"""Audit high-participation Walkure discrepancies without discarding ordinary Overjoy charts."""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator
from input_tables import Cohort, HERE, R, read_rows, write_rows


def reference(stars):
    nodes=np.genfromtxt(HERE.parent/"research/results/scale-reference.csv",delimiter=",",skip_header=1)
    x,y=nodes[:,:2].T
    clipped=np.clip(stars,x[0],x[-1])
    slopes=np.where(stars<x[0],(y[1]-y[0])/(x[1]-x[0]),(y[-1]-y[-2])/(x[-1]-x[-2]))
    return PchipInterpolator(x,y)(clipped)+(stars-clipped)*slopes


class Data:
    def __init__(self):
        self.c=Cohort()
        self.support=read_rows(R/"chart-support.tsv.gz")
        self.gauge=read_rows(R/"chart-inputs.tsv.gz")
        for rows in (self.support,self.gauge):
            if [r["md5"] for r in rows]!=self.c.keys:raise ValueError("chart order mismatch")
        self.official=self.s("walkure_hard")
        easy=self.s("walkure_easy")
        oj=self.s("oj")
        self.top_cut=float(np.nanquantile(self.official[oj==5],.9))
        self.caution=(oj==6)|(oj==7)|((oj==5)&(self.official>=self.top_cut))
        self.range=(self.official>=3)&(self.official<=26)
        self.pop=self.s("observed_players")>=1000
        self.high=self.range&self.pop&~self.caution
        self.expected=reference(self.official)
        self.peak=self.c.base[:,:8].max(1) # B retained v52 magnitudes exactly
        self.error=self.peak-self.expected

    def s(self,name):
        return np.array([float(row[name]) if row[name]!="" else np.nan for row in self.support])

    def g(self,name):
        return np.array([float(row[name]) for row in self.gauge])


def summary(mask,error):
    v=error[mask]
    if not len(v):return dict(n=0)
    return dict(n=len(v),median_absolute=round(float(np.median(abs(v))),2),
                p90_absolute=round(float(np.quantile(abs(v),.9)),2),
                beyond_50=int(sum(abs(v)>50)),beyond_100=int(sum(abs(v)>100)),
                over_100=int(sum(v>100)),under_100=int(sum(v< -100)))


def run(out):
    out.mkdir(parents=True,exist_ok=True)
    d=Data();c=d.c
    pub=d.s("public_players")>=1000
    oj=d.s("oj")
    desc=["top_oj5_proxy" if j==5 and flag else "oj6_or_7" if flag else
          "oj5_unordered" if j==5 and not np.isfinite(h) else "oj8_separate" if j==8 else "ordinary"
          for j,flag,h in zip(oj,d.caution,d.official)]
    main=np.isfinite(d.official)&d.range
    def f(x):return "" if not np.isfinite(x) else round(float(x),3)
    rows=[]
    for i,k in enumerate(c.keys):
        r=d.support[i];g=d.gauge[i]
        rows.append([k,c.titles[i],c.split[i],desc[i],r["oj"],r["public_players"],r["public_plays"],
                     r["observed_players"],r["observed_at_least_hard"],r["walkure_easy"],r["walkure_hard"],
                     f(d.peak[i]),f(d.expected[i]) if main[i] else "",f(d.error[i]) if main[i] else "",
                     *[g[n] for n in ("heads","total","default_total","easy_gain_per_head","hard_poor_loss","easy_repay_four","hard_poor_budget","recovery_heads")]])
    header=["md5","title","split","trust_group","oj","public_players","public_plays","observed_players",
            "observed_at_least_hard","walkure_easy","walkure_hard","peak8","typical_peak","signed_error",
            "heads","total","fallback_total","easy_gain","hard_poor_loss","greats_to_recover_four_easy_misses","hard_poor_budget","heads_after_peak"]
    write_rows(out/"audit-6238.tsv.gz",header,rows)
    priority=np.flatnonzero(d.high&(abs(d.error)>100))
    write_rows(out/"high-support-outliers.tsv",header,[rows[i] for i in sorted(priority,key=lambda i:-abs(d.error[i]))])
    report=dict(oj5_hard_p90=d.top_cut,observed_1000_all=int(d.pop.sum()),observed_1000_official=int((d.pop&np.isfinite(d.official)).sum()),
                public_1000_all=int(pub.sum()),observed_1000_missing_official=int((d.pop&~np.isfinite(d.official)).sum()),
                source_scope="Archived distinct players. Public scores are a separate dated snapshot.",
                populations={name:summary(mask,d.error) for name,mask in
                  (("observed_1000",d.high),("public_1000",main&pub&~d.caution),("both_1000",d.high&pub),
                   ("all_3_26",main),("qualified_legacy_holdout",d.high&np.array([c.reference.get(k,{}).get("group")=="held-out" for k in c.keys])))},
                outside_index={"cautious_with_official":int((d.caution&np.isfinite(d.official)).sum()),
                    "cautious_without_official":int((d.caution&~np.isfinite(d.official)).sum()),
                    "unranked_oj5":int(((oj==5)&~np.isfinite(d.official)).sum())})
    (out/"audit.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("out",type=Path);run(p.parse_args().out)
