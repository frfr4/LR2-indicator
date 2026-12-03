"""Compare I and its frozen H parent on the same song-family folds."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from sklearn.model_selection import GroupKFold

from contacts import H, HERE, NAMES, Study, write
from baseline import PRIMARY, keyed
from calibrate import points, cohort, calibration
from train_h import apply, fit, practice
from timeline import replay
from verify import assess, scale_error, strong
from evaluate_g import reference

OUT=HERE/'results'


def compare(d,before,after,take):
    return {k:scale_error(d,v,take) for k,v in (("H",before),("I",after))}


def held(d,x,ex,before,scores,coef):
    r=d.reviewed
    reviewed=d.high & np.isin(np.arange(len(x)),r)
    dev=d.timed & d.other & d.high & (d.c.split=="development")
    reserved=d.high & d.other & d.timed & (d.c.split=="reserved")
    eligible=reviewed|dev|reserved
    assert (dev.sum(),reserved.sum(),eligible.sum())==(84,21,177)
    assert not set(d.c.family[dev]) & set(d.c.family[r])
    prior=keyed((H/'results/judgments.tsv').read_text().splitlines()[1:])
    folds=np.full(len(x),-1)
    base=before[:,PRIMARY].copy()
    # H is refitted on each original fold. I's pressure cohort never
    # includes any family with a recorded timeline.
    for rows in (r,np.flatnonzero(dev)):
        for fold,(tr,te) in enumerate(GroupKFold(5).split(rows,groups=d.c.family[rows])):
            test=rows[te]
            model=fit(d,x[:,:,:200],rows[tr] if rows is r else r,ex,d.c.family[test])
            base[test]=apply(x[test,:,:200],model)
            folds[test]=fold
    for i in r:
        old=prior[d.votes[i][0]]
        assert old[0]==d.keys[i] and int(old[4])==folds[i]
        np.testing.assert_array_equal(base[i],np.array(old[-6:],float))
    variants={'H':base,'actions':points(x,base,coef,pressure=False),
              'unbounded_reference':points(x,base,coef,tail=False),
              'without_overlap':points(x,base,coef,overlap=False),
              'with_phase':points(x,base,coef,phase=350.),'I':points(x,base,coef)}
    report={}
    h=before.copy()
    h[np.ix_(d.timed,PRIMARY)]=base[d.timed]
    a=h.copy()
    for name,v in variants.items():
        a[np.ix_(d.timed,PRIMARY)]=v[d.timed]
        report[name]=dict(classification=assess(d,v[r],r),scale=scale_error(d,a,eligible))
    assert report['H']['classification']['winner']==83 and report['H']['scale']['beyond100']==52
    views={'H':before[r][:,PRIMARY],'I':scores[r][:,PRIMARY],
           'H_group_cv':base[r],'I_group_cv':variants['I'][r]}
    rows=[]
    for j,i in enumerate(r):
        code,p,s,note=d.votes[i]
        values=[mat[j] for mat in views.values()]
        rows.append([code,d.keys[i],'+'.join(p),'+'.join(s),note,folds[i],
                     *(NAMES[v.argmax()] for v in values),*(strong(v) for v in values),
                     *values[1],*values[2],*values[3]])
    write(OUT/'judgments.tsv',['id','md5','primary','secondary','memo','fold',*views,
          *(name+'_strong' for name in views),*NAMES,*('H_cv_'+a for a in NAMES),
          *('I_cv_'+a for a in NAMES)],rows)
    write(OUT/'held-scale.tsv',['md5','population','ruler','H','I','H_error','I_error'],
          [[d.keys[i],'votes' if reviewed[i] else 'scale_only' if dev[i] else 'reserved',
            d.ruler[i],h[i].max(),a[i].max(),round(h[i].max()-d.ruler[i],3),
            round(a[i].max()-d.ruler[i],3)] for i in np.flatnonzero(eligible)])
    result={name:assess(d,v,r) for name,v in views.items()}
    result['ablation']=report
    result['timed_out_of_family']={label:compare(d,h,a,mask) for label,mask in
               [('votes',reviewed),('scale_only',dev),('reserved',reserved),('all',eligible)]}
    print(result['I_group_cv'],result['timed_out_of_family'],flush=True)
    return result


def main(measure,fitted,direct=None,features=None):
    OUT.mkdir(exist_ok=True)
    d=Study()
    x=replay(d,measure)
    raw,labels=practice(measure)
    ex=raw[:,:,:200],labels
    t=d.timed
    assert x.shape==(6238,6,228) and t.sum()==249 and np.isfinite(x).all() and x.min()>=0.
    with gzip.open(H/'results/charts-v53h.tsv.gz','rt') as f:
        lines=f.readlines()
    before=np.array([row.split()[1:9] for row in lines],float)
    model=fit(d,x[:,:,:200],d.reviewed,ex)
    base=apply(x[:,:,:200],model)
    np.testing.assert_array_equal(base[t],before[np.ix_(t,PRIMARY)])
    coef=calibration(d,cohort(d))
    v=points(x,base,coef)
    np.testing.assert_array_equal(replay(d,fitted).squeeze(2),v)
    for src,expected,tolerance in [(direct,v,0.),(features,x,1.e-7)]:
        if src:
            native=keyed(Path(src).read_text().splitlines())
            assert native.keys()==d.events.keys()
            for md,row in native.items():
                np.testing.assert_allclose(expected[d.index[md]].ravel(),np.asarray(row,float),
                                           atol=tolerance,rtol=0.,err_msg=md)
    # The 5,989 archived summaries retain every original score and field.
    scores=before.copy()
    scores[np.ix_(t,PRIMARY)]=v[t]
    np.testing.assert_array_equal(scores[~t],before[~t])
    np.testing.assert_array_equal(scores[:,[5,7]],before[:,[5,7]])
    out=[]
    for i,line in enumerate(lines):
        cells=line.split()
        assert cells[0]==d.keys[i] and cells[-1]==("timed" if t[i] else "summary")
        if t[i]:
            cells[1:9]=[f"{a:.2f}" for a in scores[i]]
            line="\t".join(cells)+"\n"
        out.append(line)
    encoded="".join(out).encode()
    (OUT/"charts-v53i.tsv.gz").write_bytes(gzip.compress(encoded,mtime=0))
    report=dict(rows=len(scores),timed=int(t.sum()),catalog_sha256=hashlib.sha256(encoded).hexdigest())
    report["high_support"]={k:compare(d,before,scores,take) for k,take in
                      [("all",d.high),("timed",d.high&t),("summary",d.high&~t),
                       ("reserved_other",d.other&d.high&(d.c.split=="reserved"))]}
    print(report["high_support"],flush=True)
    report.update(held(d,x,ex,before,scores,coef))
    without=points(x,base,coef,overlap=False)
    ref=np.log1p(x[:,0,204:])**2.5@coef[0]
    _,start,width=coef
    mapped=np.minimum(ref,start)-width*np.expm1(-np.maximum(0.,ref-start)/width)
    write(OUT/"signals.tsv",["id","md5","NOTES_move","DELAY_move","JACK_move","CHORD_move",
          "CHORD_rotate","contact","phase","rhythm","finger","raw_ref","used_ref","without_overlap","SCRATCH"],
          [[d.votes.get(i,["-"])[0],d.keys[i],*np.round(x[i,[0,2,3,4],200],4),
            round(x[i,4,201],4),*np.round(x[i,5,200:204],4),round(ref[i],2),round(mapped[i],2),
            without[i,5],v[i,5]] for i in np.flatnonzero(t)])
    report["earlier_examples"]={d.c.titles[i]:v[i].tolist() for i in d.examples}

    bands, checks = [], []
    for k, data in (("H",before),("I",scores)):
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
    write(OUT/"high-support.tsv",["md5","title","players","HARD","source","ruler","H","I","H_error","I_error"],
          [[d.keys[i],d.c.titles[i],d.players[i],d.hard[i],"timed" if t[i] else "summary",
            d.ruler[i],before[i].max(),scores[i].max(),round(before[i].max()-d.ruler[i],2),
            round(scores[i].max()-d.ruler[i],2)] for i in np.flatnonzero(d.high)])
    # Separately extrapolate the frozen upper reference to 26.xx. Do not
    # silently change the existing population or use this extension to fit.
    upper=np.flatnonzero((d.hard>=26)&(d.hard<27))
    extrap=reference(d.hard[upper])
    write(OUT/"upper26.tsv",["md5","title","players","HARD","extrapolated","H","I","H_error","I_error"],
        [[d.keys[i],d.c.titles[i],d.players[i],d.hard[i],round(y,2),before[i].max(),scores[i].max(),
          round(before[i].max()-y,2),round(scores[i].max()-y,2)] for i,y in zip(upper,extrap)])
    unbounded=before.copy()
    unbounded[np.ix_(t,PRIMARY)]=points(x,base,coef,tail=False)[t]
    report["upper26_extrapolated"]={}
    for k,data in (("H",before),("unbounded_reference",unbounded),("I",scores)):
        e=abs(data[upper].max(1)-extrap)[d.players[upper]>=1000]
        report["upper26_extrapolated"][k]=dict(n=len(e),median=round(float(np.median(e)),2),
                                                beyond100=int(sum(e>100)))
    (OUT/"summary.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
