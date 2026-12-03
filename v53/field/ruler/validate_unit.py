"""Rebuild the physical scale inside each development fold before fitting a common display."""
import sys

import numpy as np
from sklearn.model_selection import GroupKFold

from ruler_l import OUT, Study, PRIMARY, development, fit, transform, load, PARAMETERS
from cohort_l import write
from price_k import profile, moves, unit, learn, points
from report_l import score_again
from calibrate import act, calibration, cohort


def folded(d,k,l):
    sel=np.flatnonzero(development(d))
    ik=np.searchsorted(k["ids"],sel)
    il=np.searchsorted(l["ids"],sel)
    assert np.array_equal(k["ids"][ik],sel) and np.array_equal(l["ids"][il],sel)
    obs=l["x"][il]
    x=k["x"][ik]
    j=k["j"][sel]
    train=moves(x,j,omit="alternating")
    played=moves(x,j)
    inputs=profile(x)
    r=d.ruler[sel]
    coef,knee,_=calibration(d,cohort(d))
    pressure=np.log1p(x[:,0,204:228])**2.5@coef
    raw=np.minimum(knee,pressure)-100.*np.expm1(-np.maximum(0.,pressure-knee)/100.)
    raw*=np.exp(.1264517932201242*x[:,0,232])*(1.+.08*act(pressure,720,8))

    def source(tr):
        base=learn(inputs[tr],train[tr],r[tr])
        price=unit(inputs,base)
        h=np.clip((raw-520)/260.,0.,1.)
        local=obs.copy()
        local[:,:,2]=(raw*price**((1.-h)**2*(1.+2.*h)))[:,None]
        return score_again(points(played,price),local).max(1)

    full=source(np.arange(len(sel)))
    np.testing.assert_array_equal(full,load(d)[1][sel][:,PRIMARY].max(1))
    split=GroupKFold(5).split(sel,groups=d.c.family[sel])
    folds=[]
    original=full.copy()
    by_fold=np.empty(len(r),int)
    for n,(tr,te) in enumerate(split):
        assert not set(d.c.family[sel[tr]]) & set(d.c.family[sel[te]])
        y=source(tr)
        folds.append((tr,te,y))
        original[te]=y[te]
        by_fold[te]=n
    return sel,r,full,folds,original,by_fold


def metrics(p,r):
    e=abs(p-r)
    return (*np.round([e.mean(),np.median(e),np.quantile(e,.90)],3),int(sum(e>100)))


def sweep(r,full,folds,parent):
    def valid(model):
        slope=1.+np.diff(model[1])/model[0][1]
        return slope.min()>.55 and slope.max()<1.45
    rows=[]
    for step in (50,75,100,150):
        for lam in (2,5,10,20,40,80):
            for cut in (25,60,100,300):
                args=step,lam,cut
                if not valid(fit(full,r,*args)):
                    continue
                pred=parent.copy()
                for tr,te,y in folds:
                    model=fit(y[tr],r[tr],*args)
                    if not valid(model):
                        break
                    pred[te]=transform(y[te],model,False)
                else:
                    rows.append([*args,*metrics(pred,r)])
    _,_,p90,count=metrics(parent,r)
    best=min((row for row in rows if row[-1]<=count and row[-2]<=p90),key=lambda row:row[3])
    assert tuple(best[:3])==PARAMETERS
    write(OUT/"search.tsv",["step","penalty","cut","mae","median","p90","beyond100"],rows)


def main(k_path,l_path):
    d=Study()
    ids,r,full,folds,parent,n=folded(d,np.load(k_path),np.load(l_path))
    sweep(r,full,folds,parent)
    plain=parent.copy()
    upper=parent.copy()
    for tr,te,y in folds:
        model=fit(y[tr],r[tr],*PARAMETERS)
        plain[te]=transform(y[te],model,False)
        upper[te]=transform(y[te],model)
    write(OUT/"folds.tsv",["md5","family","fold","target","L","whole_range","L1"],
          [[d.keys[i],d.c.family[i],n[a],r[a],parent[a],plain[a],upper[a]] for a,i in enumerate(ids)])
    print("468 development charts, six-axis peak",metrics(parent,r),metrics(plain,r),metrics(upper,r))


if __name__=="__main__":
    main(*sys.argv[1:])
