"""Refit by song family. Compare native timing scores and chart tables."""
from copy import copy
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from sklearn.model_selection import GroupKFold

from baseline import G, HERE, NAMES, PRIMARY, Study, keyed, previous, write
from train_h import apply, fit, practice
from timeline import replay
from verify import assess, scale_error, strong
from evaluate_g import reference
import learn as g

OUT = HERE/"results"


def compare(d, before, after, take):
    return {k:scale_error(d,v,take) for k,v in (("G",before),("H",after))}


def held(d, x, exercises, before, scores):
    r = d.reviewed
    old = keyed((G/"results/judgments.tsv").read_text().splitlines()[1:])
    fold = np.zeros(len(r),int)
    validation = np.zeros((len(r),6))
    for n,(tr,te) in enumerate(GroupKFold(5).split(r,groups=d.c.family[r])):
        model = fit(d,x,r[tr],exercises,d.c.family[r[te]])
        fold[te] = n
        validation[te] = apply(x[r[te]],model)
    for j,i in enumerate(r):
        src = old[d.votes[i][0]]
        assert src[0]==d.keys[i] and int(src[4])==fold[j]
    gcv = np.array([old[d.votes[i][0]][21:27] for i in r],float)
    views = {"G":before[r][:,PRIMARY],"H":scores[r][:,PRIMARY],
             "G_group_cv":gcv,"H_group_cv":validation}
    report = {key:assess(d,v,r) for key,v in views.items()}
    assert report["G_group_cv"]["winner"]==79
    print(report["H_group_cv"],flush=True)
    records=[]
    for j,i in enumerate(r):
        code,p,s,note=d.votes[i]
        values=[mat[j] for mat in views.values()]
        records.append([code,d.keys[i],"+".join(p),"+".join(s),note,fold[j],
                        *(NAMES[v.argmax()] for v in values),*(strong(v) for v in values),
                        *views["H"][j],*gcv[j],*validation[j]])
    write(OUT/"judgments.tsv",["id","md5","primary","secondary","memo","fold",*views,
          *(name+"_strong" for name in views),*NAMES,*("G_cv_"+a for a in NAMES),
          *("H_cv_"+a for a in NAMES)],records)

    # Keep the user split exactly as published. Refit the two scales again
    # for the disjoint set of charts that supplied no user classifications.
    ga,ha=before.copy(),scores.copy()
    ga[np.ix_(r,PRIMARY)],ha[np.ix_(r,PRIMARY)]=gcv,validation
    dev=d.timed & d.other & d.high & (d.c.split=="development")
    ids=np.flatnonzero(dev)
    assert len(ids)==84
    for tr,te in GroupKFold(5).split(ids,groups=d.c.family[ids]):
        test=ids[te]
        exclude=d.c.family[test]
        hmodel=fit(d,x,r,exercises,exclude)
        part=copy(d)
        part.high=d.high & ~np.isin(d.c.family,exclude)
        assert np.array_equal(np.flatnonzero(part.high & dev),ids[tr])
        model_g=g.fit(part,x[:,:,:80],r,(exercises[0][:48,:,:80],exercises[1][:48]))
        ga[np.ix_(test,PRIMARY)]=g.apply(x[test,:,:80],model_g)
        ha[np.ix_(test,PRIMARY)]=apply(x[test],hmodel)
    reviewed=d.high&np.isin(np.arange(len(x)),r)
    reserved=d.high&d.other&d.timed&(d.c.split=="reserved")
    eligible=reviewed|dev|reserved
    assert not set(d.c.family[ids])&set(d.c.family[r])
    report["timed_out_of_family"]={key:compare(d,ga,ha,mask) for key,mask in
                              [("votes",reviewed),("scale_only",dev),("reserved",reserved),("all",eligible)]}
    write(OUT/"held-scale.tsv",["md5","population","ruler","G","H","G_error","H_error"],
          [[d.keys[i],"votes" if reviewed[i] else "scale_only" if dev[i] else "reserved",
            d.ruler[i],ga[i].max(),ha[i].max(),round(ga[i].max()-d.ruler[i],3),
            round(ha[i].max()-d.ruler[i],3)] for i in np.flatnonzero(eligible)])
    return report


def main(measure, fitted, direct=None):
    OUT.mkdir(exist_ok=True)
    d=Study()
    x=replay(d,measure)
    ex=practice(measure)
    t=d.timed
    assert x.shape==(6238,6,200) and t.sum()==249 and np.isfinite(x).all() and x.min()>=0.
    before=previous(d)
    model=fit(d,x,d.reviewed,ex)
    v=apply(x,model)
    np.testing.assert_array_equal(replay(d,fitted).squeeze(2),v)
    if direct:
        native=keyed(Path(direct).read_text().splitlines())
        assert native.keys()==d.events.keys()
        for md,row in native.items():
            np.testing.assert_array_equal(v[d.index[md]],np.asarray(row,float),err_msg=md)
    # Missing order is unknown. Retain every G field until real BMS loading.
    scores=before.copy()
    scores[np.ix_(t,PRIMARY)]=v[t]
    np.testing.assert_array_equal(scores[~t],before[~t])
    np.testing.assert_array_equal(scores[:,[5,7]],before[:,[5,7]])
    with gzip.open(G/"results/charts-v53g.tsv.gz","rt") as f:
        lines=f.readlines()
    out=[]
    for i,line in enumerate(lines):
        cells=line.split()
        assert cells[0]==d.keys[i] and cells[-1]==("timed" if t[i] else "summary")
        if t[i]:
            cells[1:9]=[f"{a:.2f}" for a in scores[i]]
            line="\t".join(cells)+"\n"
        out.append(line)
    encoded="".join(out).encode()
    (OUT/"charts-v53h.tsv.gz").write_bytes(gzip.compress(encoded,mtime=0))
    report=dict(rows=len(scores),timed=int(t.sum()),catalog_sha256=hashlib.sha256(encoded).hexdigest())
    report["high_support"]={k:compare(d,before,scores,take) for k,take in
                      [("all",d.high),("timed",d.high&t),("summary",d.high&~t),
                       ("reserved_other",d.other&d.high&(d.c.split=="reserved"))]}
    print(report["high_support"],flush=True)
    report.update(held(d,x,ex,before,scores))
    report["earlier_examples"]={d.c.titles[i]:v[i].tolist() for i in d.examples}

    bands, checks = [], []
    for k, data in (("G",before),("H",scores)):
        six = data[:,PRIMARY]
        for grade in range(3,27):
            take = (d.hard>=grade)&(d.hard<grade+1)
            for pop,mask in (("all",take),("1000+",take&(d.players>=1000)),("timed1000+",take&t&(d.players>=1000))):
                counts = np.bincount(six[mask].argmax(1),minlength=6)
                peaks = data[mask].max(1)
                bands.append([grade,pop,k,len(peaks),sum(t[mask]),
                              *(np.round(np.quantile(peaks,[.1,.5,.9]),2) if len(peaks) else [""]*3),*counts])
        for group,mask in (("other",d.other),("holdout",d.other&(d.c.split=="holdout")),("timed",d.other&t)):
            for j,a in enumerate(NAMES):
                take = d.tags[:,j]&mask
                checks.append([group,k,a,int(take.sum()),int((six[take].argmax(1)==j).sum()),
                               int((six[take,j]>=.8*six[take].max(1)).sum())])
    write(OUT/"specialists.tsv",["group","model","axis","n","first","strong"],checks)
    write(OUT/"hard-bands.tsv",["HARD","players","model","n","timed","p10","p50","p90",*NAMES],bands)
    write(OUT/"high-support.tsv",["md5","title","players","HARD","source","ruler","G","H","G_error","H_error"],
          [[d.keys[i],d.c.titles[i],d.players[i],d.hard[i],"timed" if t[i] else "summary",
            d.ruler[i],before[i].max(),scores[i].max(),round(before[i].max()-d.ruler[i],2),
            round(scores[i].max()-d.ruler[i],2)] for i in np.flatnonzero(d.high)])
    # Separately extrapolate the frozen upper reference to 26.xx. Do not
    # silently change the existing population or use this extension to fit.
    upper=np.flatnonzero((d.hard>=26)&(d.hard<27))
    extrap=reference(d.hard[upper])
    write(OUT/"upper26.tsv",["md5","title","players","HARD","extrapolated","G","H","G_error","H_error"],
        [[d.keys[i],d.c.titles[i],d.players[i],d.hard[i],round(y,2),before[i].max(),scores[i].max(),
          round(before[i].max()-y,2),round(scores[i].max()-y,2)] for i,y in zip(upper,extrap)])
    report["upper26_extrapolated"]={}
    for k,data in (("G",before),("H",scores)):
        e=abs(data[upper].max(1)-extrap)[d.players[upper]>=1000]
        report["upper26_extrapolated"][k]=dict(n=len(e),median=round(float(np.median(e)),2),
                                                beyond100=int(sum(e>100)))
    (OUT/"summary.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
