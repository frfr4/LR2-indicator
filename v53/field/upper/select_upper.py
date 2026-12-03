"""Choose the extrapolation only on the development folds and lower-count support."""
import sys
import numpy as np

from upper_l import OUT, display, Study, load, learn, write, PRIMARY
from validate_unit import folded, fit, metrics, PARAMETERS
from evaluate_g import reference


def support(d):
    above=(d.hard>=26)&(d.hard<27)
    test=above&(d.players>=1000)
    ordinary=np.array([row["trust_group"]=="ordinary" for row in d.stats])
    use=above & ~test & d.other & ordinary & (d.c.split=="development")
    use&=~np.isin(d.c.family,d.c.family[test])
    assert use.sum()==test.sum()==11
    return use


def main(k,l):
    d=Study()
    ids,r,full,folds,original,_=folded(d,np.load(k),np.load(l))
    use=support(d)
    weak=load(d)[1][use][:,PRIMARY].max(1)
    target=reference(d.hard[use])
    model=learn(d)
    write(OUT/"support.tsv",["md5","family","players","HARD","L_peak","extrapolated"],
        [[d.keys[i],d.c.family[i],int(d.players[i]),d.hard[i],v,t]
        for i,v,t in zip(np.flatnonzero(use),weak,target)])
    rows=[]
    models=[(te,y[te],fit(y[tr],r[tr],*PARAMETERS)) for tr,te,y in folds]
    grid=np.arange(0.,1600.,.01)
    for start in (750.,780.,800.):
        for width in (20.,35.,50.,75.,100.,150.):
            pred=original.copy()
            for te,y,m in models:
                pred[te]=display(y,m,start,width)
            est=display(weak,model,start,width)
            average=np.mean(np.r_[abs(pred-r),abs(est-target)])
            slope=np.diff(display(grid,model,start,width))/.01
            rows.append([int(start),int(width),*metrics(pred,r),*metrics(est,target),average,
                         float(slope.min()),float(slope.max())])
    eligible=[r for r in rows if r[-2]>0.]
    choice=min(eligible,key=lambda r:r[-3])
    assert choice[:2]==[750,75]
    write(OUT/"extensions.tsv",["start","width",*(a+"_"+m for a in ["folds","support"]
        for m in ["mae","median","p90","beyond100"]),"pooled_mae","min_slope","max_slope"],rows)
    print("selected",choice)


if __name__=="__main__":
    main(*sys.argv[1:])
