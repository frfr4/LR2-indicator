"""Remove input channels before fitting. Never change the published H coefficients."""
import csv
import sys
import numpy as np
from sklearn.model_selection import GroupKFold

from baseline import HERE, PRIMARY, Study, previous, write
from train_h import fit, apply, practice
from timeline import replay
from verify import assess, scale_error


def mask(x, label):
    v=x.copy()
    # A bank has five summaries per action. Drop whole mixed terms that
    # contain the action, so their contributions cannot leak into the fit.
    def drop(axis, *groups):
        for group in groups:
            start=80+5*group
            v[:,axis,start:start+5]=0.
    if label=="G_inputs":
        v[:,:,80:]=0.
    elif label=="no_new_keys":
        v[:,:5,80:]=0.
    elif label=="no_new_deck":
        v[:,5,80:]=0.
    elif label=="no_split_opposition_pivot":
        drop(0,0,1,14)
        drop(1,0,1,2)
        drop(2,5)
        drop(3,4,7)
        drop(4,2,3)
        v[:,1,160:162]=0.
    elif label=="no_group_change_skip":
        drop(1,5,6)
        drop(3,1,2)
        v[:,1,163]=0.
    else:
        assert label=="H"
    return v


def run(d,x,exercises):
    r=d.reviewed
    high=d.timed & d.high & d.other
    extra=np.flatnonzero(high & (d.c.split=="development"))
    reserve=np.flatnonzero(high & (d.c.split=="reserved"))
    full=previous(d)
    include=np.zeros(len(x),bool)
    for ids in (r,extra):
        for tr,te in GroupKFold(5).split(ids,groups=d.c.family[ids]):
            test=ids[te]
            model=fit(d,x,ids[tr] if ids is r else r,exercises,d.c.family[test])
            full[np.ix_(test,PRIMARY)]=apply(x[test],model)
            include[test]=True
    full[np.ix_(reserve,PRIMARY)]=apply(x[reserve],fit(d,x,r,exercises))
    include[reserve]=True
    assert sum(include & d.high)==177
    scores=full[np.ix_(r,PRIMARY)]
    a=assess(d,scores,r)
    b=scale_error(d,full,d.high & include)
    return scores,[a[k] for k in ("winner","hard26","covered","exact","exact_all","ranked")]+[
        b[k] for k in ("median","p90","beyond100")]


if __name__=="__main__":
    d=Study()
    x=replay(d,sys.argv[1])
    z,y=practice(sys.argv[1])
    out=HERE/"results"
    with (out/"judgments.tsv").open() as f:
        rows=list(csv.DictReader(f,delimiter="\t"))
    from inputs import NAMES
    expected=np.array([[float(row["H_cv_"+name]) for name in NAMES] for row in rows])
    assert [row["md5"] for row in rows]==[d.keys[i] for i in d.reviewed]
    header=["inputs","winner97","hard26_13","joint13","joint_exact13","exact97","ranked45",
            "median177","p90_177","beyond100_177"]
    results=[]
    for label in ("H","G_inputs","no_new_keys","no_new_deck","no_split_opposition_pivot","no_group_change_skip"):
        score,row=run(d,mask(x,label),(mask(z,label),y))
        if label=="H":
            np.testing.assert_array_equal(score,expected)
            assert row[-3:]==[60.14,151.29,52]
        results.append([label,*row])
        print(*results[-1],flush=True)
    write(out/"ablation.tsv",header,results)
