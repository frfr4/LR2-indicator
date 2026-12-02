"""Estimate per-pattern evidence from performed actions, using only registered specialists for contrasts."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from audit import Data
from input_tables import R, write_rows
from cohort import AXES, PRIMARY, keyed
from pattern_trial import stats

KINDS=("NOTES","JACK","DELAY","SCRATCH")
IDS=[AXES.index(g) for g in KINDS]
FEATURES=("fresh","short_repeat","grip","anchor_return","split","spread","restrike","deck","deck_repeat",
          "deck_outer","deck_hold","unexplained","same_key","busy","held","mapped_scratch")
# A channel must carry evidence of the action before its specialist bonus turns on.
OWN=(0,1,4,7)


def features(m):
    signal=m[:,21:93].reshape(-1,12,6)
    rate=.55*signal[:,:,1]+.30*signal[:,:,3]+.15*signal[:,:,2]
    key=np.maximum(1.,rate[:,0])
    mini=.50*m[:,107]+.35*m[:,110]+.15*m[:,108]
    cols=(rate[:,4],mini,rate[:,3],m[:,116],13.5*np.sinh(m[:,10]/720.),
          (m[:,16]/12.5)**(1/1.27),15*np.sinh(m[:,17]/720.),rate[:,6],rate[:,7],rate[:,9],
          rate[:,11],m[:,105]*key,rate[:,2],rate[:,1],rate[:,5],rate[:,8])
    return np.log1p(np.column_stack(cols)/key[:,None])


def fit(x,labels,mask):
    positive=np.array([[name in lab for name in KINDS] for lab in labels])
    support=positive.sum(1)>0
    pars=[]
    for j in range(len(KINDS)):
        take=mask&support
        y=positive[take,j]
        yall=positive[take]
        # Multi-table charts may support several actions. Non-membership in a
        # specialist table is never a negative example from the unlabelled corpus.
        weights=np.where(y,1./max(1,y.sum()),0.)
        for k in range(len(KINDS)):
            if k==j:continue
            comparison=(~y)&yall[:,k]
            if comparison.any():weights[comparison]+=1./((len(KINDS)-1)*comparison.sum())
        weights*=len(y)/(2.*max(1.,weights.sum()/2))
        model=LogisticRegression(C=.65,max_iter=600,random_state=53)
        model.fit(x[take],y,sample_weight=weights)
        pars.append([model.intercept_[0],*model.coef_[0]])
    return np.array(pars)


def evidence(x,pars):
    logit=x@pars[:,1:].T+pars[:,0]
    return np.maximum(0.,np.tanh(.5*logit))*np.minimum(1.,x[:,OWN]/.06)


def apply(b,ev,weight,span,x,domain,delay_gain=.0):
    v=b.copy()
    # Incomplete windows retain the directly observed native short-phrase response.
    window=np.clip(span/4.,0.,1.)
    # Outside the range supported by 1,000-player reference charts retain the unbounded B scale.
    weight=weight*np.clip((domain[1]-b.max(1))/(domain[1]-domain[0]),0.,1.)
    v[:,IDS]*=1.+weight[:,None]*ev*(window*window*(3.-2.*window))[:,None]
    # A genuinely staggered hit still needs two distinct timings beside a strong jack
    # or scratch. Continuous support also protects a secondary from an all-or-nothing logit.
    sustain=window*window*(3.-2.*window)
    split=np.expm1(x[:,4])
    v[:,2]*=1.+weight*delay_gain*(split/(.45+split))*sustain
    # Keep independently observed returning chord grips competitive when a finger repeats.
    grip=np.expm1(x[:,2])*np.expm1(x[:,3])
    # A jack may be the anchor of a moving chord. Carry its bonus onto CHORD
    # only as far as the measured changing grip and its actual returning finger support.
    demand=np.expm1(x)
    shared=np.clip((demand[:,2]-demand[:,1])/np.maximum(1.e-9,demand[:,1]),0.,1.)*np.minimum(1.,demand[:,3]/np.maximum(1.e-9,demand[:,12]))
    direct=grip/(grip+.36)
    chord=direct+(1.-direct)*ev[:,1]*shared
    v[:,4]*=1.+weight*chord*sustain
    orig=b[:,PRIMARY].max(1);new=v[:,PRIMARY].max(1)
    factor=np.divide(orig,new,out=np.ones_like(orig),where=new>0.)
    # Unchanged, independently active companion axes retain part of their magnitude.
    primary=v[:,PRIMARY]*factor[:,None]
    support=np.column_stack((ev[:,0],x[:,11],split/(split+.45),ev[:,1],chord,ev[:,3]))
    primary+=(.5+.4*np.clip(support,0.,1.))*np.maximum(0.,b[:,PRIMARY]-primary)
    # Restore a measured companion in its own absolute unit. If this would pass a
    # stronger learned action, distribute the available interval up to the peak.
    # The map is increasing and fixes the maximum; unrelated weak axes receive no lift.
    units=np.column_stack((demand[:,0],demand[:,11],split,demand[:,1]+demand[:,12],
                           np.sqrt(grip),demand[:,7]+demand[:,8]+demand[:,10]))
    verified=1.-np.exp(-5.*units)
    learned=primary.copy()
    for j in range(len(PRIMARY)):
        here=learned[:,j]
        target=np.minimum(b[:,PRIMARY[j]],.97*orig)
        lift=verified[:,j]*np.maximum(0.,target-here)
        distance=np.maximum(1.e-9,orig-here)
        above=(learned>=here[:,None])&(here[:,None]>0.)
        restored=learned+np.where(above,lift[:,None]*(orig[:,None]-learned)/distance[:,None],0.)
        primary=np.maximum(primary,restored)
    v[:,PRIMARY]=np.round(primary,2)
    return v


def run(out):
    d=Data();c=d.c
    with gzip.open(R.parents[1]/"research/results/charts-v53.tsv.gz","rt") as f:brows=keyed(f.read().splitlines())
    b=np.array([brows[k][:8] for k in c.keys],float)
    x=features(c.motion);dev=c.split=="development"
    folds=np.array([int(hashlib.sha256(f.encode()).hexdigest()[:8],16)%5 for f in c.family])
    cv=np.zeros((len(b),4))
    for fold in range(5):
        test=dev&(folds==fold)
        cv[test]=evidence(x[test],fit(x,c.labels,dev&~test))
    report={"development_family_cross_validation":{}}
    base=stats(b[:,PRIMARY],c.labels,dev)
    weights=(0.,.15,.30,.55,.9,1.3)
    domain=np.quantile(d.peak[dev&d.high],[.99,1.])
    viable=[]
    for w in weights:
        for delay_gain in ((0.,) if w==0. else (.25,.5,1.,1.5)):
            temp=apply(b,cv,w,c.motion[:,20],x,domain,delay_gain)
            trial=stats(temp[:,PRIMARY],c.labels,dev)
            report["development_family_cross_validation"][f"{w}/{delay_gain}"]=trial
            if w and all(all(a>=bb for a,bb in zip(trial[g][1:],base[g][1:])) for g in base):
                gain=sum((trial[g][1]-base[g][1]+trial[g][2]-base[g][2])/max(1,base[g][0]) for g in KINDS)
                if gain>0:viable.append((gain,w,delay_gain))
    _,selected,delay_gain=max(viable,default=(0.,0.,0.))
    pars=fit(x,c.labels,dev);ev=evidence(x,pars)
    p=apply(b,ev,selected,c.motion[:,20],x,domain,delay_gain)
    assert np.array_equal(p[:,PRIMARY].max(1),b[:,PRIMARY].max(1)) and np.array_equal(p==0,b==0)
    for name,mask in (("all",np.ones(len(b),bool)),("holdout",c.split=="holdout"),("reserved",c.split=="reserved"),("1000_players",d.pop)):
        report[name]={"B":stats(b[:,PRIMARY],c.labels,mask),"selected":stats(p[:,PRIMARY],c.labels,mask)}
        for k,s in (("B",b),("selected",p)):
            a=s[mask][:,PRIMARY];report[name][k]["at_least_two_over_80pct"]=int(((a>=.8*a.max(1)[:,None]).sum(1)>=2).sum())
    report["weight"]=selected
    report["delay_gain"]=delay_gain
    (out/"pattern-validation.json").write_text(json.dumps(report,indent=2)+"\n")
    (out/"pattern-model.json").write_text(json.dumps(dict(features=FEATURES,kinds=KINDS,weight=selected,delay_gain=delay_gain,domain=domain.tolist(),parameters=pars.tolist()),indent=2)+"\n")
    header=["#pragma once","namespace chart_radar::v53::risk {",
        f"inline constexpr double weight={selected:.17g}, delayGain={delay_gain:.17g};",
        f"inline constexpr double supportStart={domain[0]:.17g}, supportEnd={domain[1]:.17g};",
        "inline constexpr double parameters[4][17]={"]
    header.extend("    {"+", ".join(format(v,".17g") for v in row)+"}," for row in pars)
    (out/"pattern_weights.hpp").write_text("\n".join([*header,"};","}"])+"\n")
    write_rows(out/"pattern-scores.tsv.gz",["md5",*AXES],([md,*row] for md,row in zip(c.keys,p)))


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("out",type=Path);run(p.parse_args().out)
