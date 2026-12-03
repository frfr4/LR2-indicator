"""Exact replay of K and both of J's family splits. No original BMS required."""
import csv
from pathlib import Path
import sys
import numpy as np
from sklearn.model_selection import GroupKFold

from audit_k import Study, HERE, J, NAMES, PRIMARY, previous, unpack, keyed
from timeline_k import timed, originals, gathered, measure
from price_k import development, profile, learn, moves, points, unit, export
from audit_j import previous as before_j
from clock_j import replay
from calibrate import calibration, cohort, points as parent
from response_j import points as response
from scale_j import coefficient
from train_h import practice, fit, apply


def refit(d,x,ids,j,measure_j,measure_i):
    # The existing H model was trained on the I clock. Keep that clock
    # and the exact family splits when predicting the archived J folds.
    original=replay(d,measure_j,"--original-clock")[:,:,:200]
    raw,labels=practice(measure_i)
    exercises=raw[:,:,:200],labels
    data=np.zeros((len(d.keys),6,233))
    data[ids]=x[:,:,:233]
    dev=d.timed & d.high & d.other & (d.c.split=="development")
    rows=d.reviewed
    model=calibration(d,cohort(d))
    beta=coefficient(d,before_j(d)[0])
    held=j.copy()
    split=np.full(len(data),-1)
    for group in (rows,np.flatnonzero(dev)):
        for fold,(tr,te) in enumerate(GroupKFold(5).split(group,groups=d.c.family[group])):
            test=group[te]
            fitted=fit(d,original,group[tr] if group is rows else rows,exercises,d.c.family[test])
            parent_values=parent(data[test,:,:228],apply(data[test,:,:200],fitted),model)
            held[test]=response(data[test],parent_values,beta)
            split[test]=fold
    for i,v in unpack(d).items():
        np.testing.assert_array_equal(held[i],v)
    eligible=np.zeros(len(data),bool)
    with (J/"results/held-scale.tsv").open() as f:
        old=previous(d)[0]
        for row in csv.DictReader(f,delimiter="\t"):
            i=d.index[row["md5"]]
            eligible[i]=True
            assert max(held[i].max(),old[i,5],old[i,7])==float(row["J"])
    assert eligible.sum()==177
    return held,eligible,split


def check(d,measure_k,score_k,score_j,measure_j,measure_i,direct=None,features=None):
    clocks=dict(originals(d))
    clocks.update(gathered(d))
    ids,x=measure(d,measure_k,clocks)
    np.testing.assert_array_equal(ids,np.flatnonzero(timed(d)))
    assert len(ids)==1188 and np.isfinite(x).all()
    print("timelines",len(ids),flush=True)
    j=np.zeros((len(d.keys),6))
    check,score=measure(d,score_j,clocks)
    np.testing.assert_array_equal(ids,check)
    j[ids]=score[:,:,0]
    np.testing.assert_array_equal(j[d.timed],previous(d)[0][np.ix_(d.timed,PRIMARY)])
    train=development(d)[ids]
    unit_inputs=profile(x)
    motion=moves(x,j[ids])
    frozen=moves(x,j[ids],omit="alternating")
    model=learn(unit_inputs[train],frozen[train],d.ruler[ids[train]])
    assert export(model)==(HERE/"model_k.hpp").read_text()
    price=unit(unit_inputs,model)
    k=points(motion,price)
    check,native=measure(d,score_k,clocks)
    np.testing.assert_array_equal(ids,check)
    np.testing.assert_array_equal(native[:,:,0],k)
    for source,reference,atol in ((direct,k,0.),(features,x,1.e-7)):
        if source:
            rows=keyed(Path(source).read_text().splitlines())
            assert set(rows)==set(clocks)
            values=np.asarray([rows[d.keys[i]] for i in ids],float).reshape(reference.shape)
            np.testing.assert_allclose(reference,values,atol=atol,rtol=0.)
            print("direct max absolute difference",np.max(abs(values-reference)),flush=True)
    print("J and K scores verified",flush=True)
    folded,eligible,split=refit(d,x,ids,j,measure_j,measure_i)
    price_cv=price.copy()
    rows=np.flatnonzero(train)
    for fold,(tr,te) in enumerate(GroupKFold(5).split(rows,groups=d.c.family[ids[rows]])):
        a,b=rows[tr],rows[te]
        fit_k=learn(unit_inputs[a],frozen[a],d.ruler[ids[a]])
        price_cv[b]=unit(unit_inputs[b],fit_k)
        split[ids[b]]=fold
    return dict(ids=ids,x=x,j=j,k=k,price=price,price_cv=price_cv,folded=folded,eligible=eligible,split=split)


if __name__=="__main__":
    result=check(Study(),*sys.argv[2:])
    np.savez(sys.argv[1],**result)
