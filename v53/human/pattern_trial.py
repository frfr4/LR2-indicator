"""Development-only selection of a common human-reference contribution to the game's six axes."""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from study import Cohort
from cohort import AXES, PRIMARY, keyed
from demand import GROUPS, actions
from profile import reference_for
from reference import GRADES, pressures

HERE=Path(__file__).resolve().parent
AXIS_NAMES=[AXES[i] for i in PRIMARY]
REGISTRATIONS=("NOTES","JACK","CHORD","DELAY","SCRATCH")


def normalized(x):
    peak=x.max(axis=1,keepdims=True)
    return np.divide(x,peak,out=np.zeros_like(x),where=peak>0)


def common_profile(motion, path):
    features, groups, keyboard, platter=actions(motion)
    order=[GROUPS.index(k) for k in AXIS_NAMES]
    profiles=[]
    for grade in GRADES:
        views=[]
        for gauge in ("hard","easy"):
            for scenario,raw in (("keyboard",keyboard),("platter",platter)):
                ref=reference_for(path,features,gauge,scenario,grade)
                load,_=pressures(raw,groups,ref)
                views.append(normalized(load[:,order]))
        # Only shared evidence across equipment/gauge assumptions enters the game trial.
        profiles.append(np.min(views,axis=0))
    return np.mean(profiles,axis=0)


def stats(scores,labels,select):
    by_kind={}
    for name in REGISTRATIONS:
        idx=AXIS_NAMES.index(name)
        choose=select & np.array([name in lab for lab in labels])
        subset=scores[choose]
        # Pessimistic tie rule, including the second position.
        n=(subset>=subset[:,idx,None]).sum(1)
        by_kind[name]=[int(choose.sum()),int(((n<=1)&(subset[:,idx]>0)).sum()),
                       int(((n<=2)&(subset[:,idx]>0)).sum())]
    won=0; mixed=0
    for i in np.flatnonzero(select):
        ids=[AXIS_NAMES.index(g) for g in labels[i] if g in AXIS_NAMES]
        if len(ids)!=2:continue
        mixed+=1
        won+=all(scores[i,k]>0 and (scores[i]>=scores[i,k]).sum()<=2 for k in ids)
    by_kind["both_registered_in_top2"]=[mixed,int(won)]
    return by_kind


def run(output,reference,source):
    c=Cohort()
    with gzip.open(source,"rt",encoding="utf8") as f:table=keyed(f.read().splitlines())
    assert set(table)==set(c.keys)
    old=np.array([table[md] for md in c.keys],float)[:,PRIMARY]
    unit=normalized(old)
    human=common_profile(c.motion,reference)
    weights=(0.,.125,.25,.5,.75,1.)
    dev=c.split=="development"
    result={"development":{}}
    def candidate(weight):
        shape=(1.-weight)*unit+weight*human
        shape[old==0]=0.
        return np.round(old.max(1,keepdims=True)*normalized(shape),2)
    for w in weights:
        result["development"][str(w)]=stats(candidate(w),c.labels,dev)
    original=result["development"]["0.0"]
    passing=[]
    for w in weights[1:]:
        trial=result["development"][str(w)]
        noninferior=all(all(a>=b for a,b in zip(trial[n][1:],original[n][1:])) for n in original)
        improved=any(any(a>b for a,b in zip(trial[n][1:],original[n][1:])) for n in REGISTRATIONS)
        if noninferior and improved:passing.append(w)
    chosen=max(passing,default=0.)
    result["selected_weight"]=chosen
    result["eligible_weights"]=passing
    if chosen:
        for name,mask in (("previously_seen_holdout",c.split=="holdout"),
                          ("reserved",c.split=="reserved"),("all",np.full(len(dev),True))):
            result[name]={"v53B":stats(old,c.labels,mask),"selected":stats(candidate(chosen),c.labels,mask)}
    output.write_text(json.dumps(result,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("--reference",type=Path,default=HERE/"results/motion-reference.csv")
    p.add_argument("--source",type=Path,default=HERE.parent/"research/results/charts-v53.tsv.gz")
    a=p.parse_args()
    run(a.out,a.reference,a.source)
