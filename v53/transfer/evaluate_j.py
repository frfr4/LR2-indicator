"""Compare J and its frozen I parent on the same song-family folds."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from sklearn.model_selection import GroupKFold

from audit_j import I, HERE, NAMES, Study, write, previous
from scale_j import coefficient, cost
from response_j import points
from baseline import PRIMARY, keyed
from calibrate import points as parent, cohort, calibration
from train_h import apply, fit, practice
from clock_j import replay
from verify import assess, scale_error, strong
from evaluate_g import reference

OUT=HERE/'results'


def compare(d,before,after,take):
    return {k:scale_error(d,v,take) for k,v in (("I",before),("J",after))}


def held(d,x,original,iv,ex,before,scores,coef,beta,basic,full_model):
    r=d.reviewed
    reviewed=d.high & np.isin(np.arange(len(x)),r)
    dev=d.timed & d.other & d.high & (d.c.split=="development")
    reserved=d.high & d.other & d.timed & (d.c.split=="reserved")
    eligible=reviewed|dev|reserved
    assert (dev.sum(),reserved.sum(),eligible.sum())==(84,21,177)
    assert not set(d.c.family[dev]) & set(d.c.family[r])
    prior=keyed((I/'results/judgments.tsv').read_text().splitlines()[1:])
    folds=np.full(len(x),-1)
    base=before[:,PRIMARY].copy()
    prepared=iv.copy()
    simple=x.copy()
    simple[:,1,105:115]=basic[:,1,105:115]
    simple[:,1,163]=basic[:,1,163]
    simple[:,3,85:95]=basic[:,3,85:95]
    np.testing.assert_array_equal(simple,basic)
    fixed=parent(simple[:,:,:228],apply(simple[:,:,:200],full_model),coef)
    # H is refitted on each original fold. I's pressure cohort never
    # includes any family with a recorded timeline.
    for rows in (r,np.flatnonzero(dev)):
        for fold,(tr,te) in enumerate(GroupKFold(5).split(rows,groups=d.c.family[rows])):
            test=rows[te]
            model=fit(d,original[:,:,:200],rows[tr] if rows is r else r,ex,d.c.family[test])
            base[test]=parent(original[test,:,:228],apply(original[test,:,:200],model),coef)
            prepared[test]=parent(x[test,:,:228],apply(x[test,:,:200],model),coef)
            fixed[test]=parent(simple[test,:,:228],apply(simple[test,:,:200],model),coef)
            folds[test]=fold
    for i in r:
        old=prior[d.votes[i][0]]
        assert old[0]==d.keys[i] and int(old[4])==folds[i]
        np.testing.assert_array_equal(base[i],np.array(old[-6:],float))
    variants={"I":base,"without_both":points(original,base,beta),"without_smoothing":points(simple,fixed,beta)}
    for name in ("return","flow","anchor","pair","wrist","phase","scale","tail","risk"):
        variants["without_"+name]=points(x,prepared,beta,omit=name)
    variants["J"]=points(x,prepared,beta)
    report={}
    h=before.copy()
    h[np.ix_(d.timed,PRIMARY)]=base[d.timed]
    saved=keyed((I/'results/held-scale.tsv').read_text().splitlines()[1:])
    assert set(saved)==set(np.array(d.keys)[eligible])
    for md,rec in saved.items():
        assert h[d.index[md]].max()==float(rec[3]),md
    for name,v in variants.items():
        a=before.copy()
        a[np.ix_(d.timed,PRIMARY)]=v[d.timed]
        report[name]=dict(classification=assess(d,v[r],r),scale=scale_error(d,a,eligible))
    a=before.copy()
    a[np.ix_(d.timed,PRIMARY)]=variants["J"][d.timed]
    assert report["I"]["classification"]["winner"]==90 and report["I"]["scale"]["beyond100"]==48
    write(OUT/"errors.tsv",["md5","id","title","HARD","players","target","I_peak","J_peak",
          "I_error","J_error","axis","J_without_both","J_without_smoothing","J_without_return","J_without_flow","J_without_anchor",
          "J_without_pair","J_without_wrist","J_without_phase","J_without_scale","J_without_tail","J_without_risk"],
          [[d.keys[i],d.votes.get(i,["-"])[0],d.c.titles[i],d.hard[i],d.players[i],d.ruler[i],
            h[i].max(),a[i].max(),round(h[i].max()-d.ruler[i],3),round(a[i].max()-d.ruler[i],3),
            NAMES[variants["J"][i].argmax()],
            *(max(v[i].max(),h[i,[5,7]].max()) for k,v in variants.items() if k.startswith("without_"))]
           for i in sorted(np.flatnonzero(eligible),key=lambda i:-abs(a[i].max()-d.ruler[i]))])
    views={'I':before[r][:,PRIMARY],'J':scores[r][:,PRIMARY],
           'I_group_cv':base[r],'J_group_cv':variants['J'][r]}
    rows=[]
    for j,i in enumerate(r):
        code,p,s,note=d.votes[i]
        values=[mat[j] for mat in views.values()]
        rows.append([code,d.keys[i],'+'.join(p),'+'.join(s),note,folds[i],
                     *(NAMES[v.argmax()] for v in values),*(strong(v) for v in values),
                     *values[1],*values[2],*values[3]])
    write(OUT/'judgments.tsv',['id','md5','primary','secondary','memo','fold',*views,
          *(name+'_strong' for name in views),*NAMES,*('I_cv_'+a for a in NAMES),
          *('J_cv_'+a for a in NAMES)],rows)
    write(OUT/'held-scale.tsv',['md5','population','ruler','I','J','I_error','J_error'],
          [[d.keys[i],'votes' if reviewed[i] else 'scale_only' if dev[i] else 'reserved',
            d.ruler[i],h[i].max(),a[i].max(),round(h[i].max()-d.ruler[i],3),
            round(a[i].max()-d.ruler[i],3)] for i in np.flatnonzero(eligible)])
    result={name:assess(d,v,r) for name,v in views.items()}
    result['ablation']=report
    result['timed_out_of_family']={label:compare(d,h,a,mask) for label,mask in
               [('votes',reviewed),('scale_only',dev),('reserved',reserved),('all',eligible)]}
    print(result['J_group_cv'],result['timed_out_of_family'],flush=True)
    return result


def main(measure,fitted,parent_measure,direct=None,features=None):
    OUT.mkdir(exist_ok=True)
    d=Study()
    x=replay(d,measure)
    original=replay(d,measure,"--original-clock")
    np.testing.assert_array_equal(x[:,5],original[:,5])
    np.testing.assert_array_equal(x[:,:,228:],original[:,:,228:])
    raw,labels=practice(parent_measure)
    ex=raw[:,:,:200],labels
    t=d.timed
    assert raw.shape[2]==228  # frozen I training exercises
    assert x.shape==(6238,6,233) and t.sum()==249 and np.isfinite(x).all() and x.min()>=0.
    before,lines=previous(d)
    beta=coefficient(d,before)
    q=cost(d)
    np.testing.assert_allclose(x[:,:,232],np.repeat(q[:,None],6,axis=1),atol=1.e-9)
    model=fit(d,original[:,:,:200],d.reviewed,ex)
    coef=calibration(d,cohort(d))
    iv=parent(x[:,:,:228],apply(x[:,:,:200],model),coef)
    cold=parent(original[:,:,:228],apply(original[:,:,:200],model),coef)
    np.testing.assert_array_equal(cold[t],before[np.ix_(t,PRIMARY)])
    v=points(x,iv,beta)
    np.testing.assert_array_equal(replay(d,fitted).squeeze(2),v)
    for src,expected,tolerance in [(direct,v,0.),(features,x,1.e-7)]:
        if src:
            native=keyed(Path(src).read_text().splitlines())
            assert native.keys()==d.events.keys()
            for md,row in native.items():
                np.testing.assert_allclose(expected[d.index[md]].ravel(),np.asarray(row,float),
                                           atol=tolerance,rtol=0.,err_msg=md)
    # Without a clock only the header term can be applied.
    scores=before.copy()
    scores[np.ix_(t,PRIMARY)]=v[t]
    risk_only=~t & (q>0.)
    assert risk_only.sum()==34 and (t & (q>0.)).sum()==5
    scores[np.ix_(risk_only,PRIMARY)]=np.round(before[np.ix_(risk_only,PRIMARY)]*np.exp(beta*q[risk_only,None]),2)
    np.testing.assert_array_equal(scores[~(t|risk_only)],before[~(t|risk_only)])
    np.testing.assert_array_equal(scores[:,[5,7]],before[:,[5,7]])
    out=[]
    for i,line in enumerate(lines):
        cells=line.split()
        assert cells[0]==d.keys[i] and cells[-1]==("timed" if t[i] else "summary")
        if t[i] or risk_only[i]:
            cells[1:9]=[f"{a:.2f}" for a in scores[i]]
            line="\t".join(cells)+"\n"
        out.append(line)
    encoded="".join(out).encode()
    (OUT/"charts-v53j.tsv.gz").write_bytes(gzip.compress(encoded,mtime=0))
    report=dict(rows=len(scores),timed=int(t.sum()),catalog_sha256=hashlib.sha256(encoded).hexdigest())
    report["high_support"]={k:compare(d,before,scores,take) for k,take in
                      [("all",d.high),("timed",d.high&t),("summary",d.high&~t),
                       ("reserved_other",d.other&d.high&(d.c.split=="reserved"))]}
    print(report["high_support"],flush=True)
    basic=replay(d,measure,"--prepared-only")
    report.update(held(d,x,original,iv,ex,before,scores,coef,beta,basic,model))
    write(OUT/'signals.tsv',["id","md5","familiar","changed","pulse","identical","retained",
         "handover","new_pair","cross","return","reach","phase","key_movement","strain","log_cost",*NAMES],
          [[d.votes.get(i,["-"])[0],d.keys[i],*np.round(x[i,[0,3,4],228:230].ravel(),5),
            round(x[i,4,230],5),*np.round(x[i,5,228:232],5),round(np.sqrt(x[i,0,219]*x[i,0,227]),5),
            round(np.sqrt(x[i,0,214]*x[i,0,222]),5),round(q[i],6),*v[i]]
           for i in np.flatnonzero(t)])
    dev=set(cohort(d))
    write(OUT/'risk.tsv',["md5","title","timed","development","players","HARD","total","poor_loss",
          "factor","target","I_peak","J_without_risk","J_peak"],
          [[d.keys[i],d.c.titles[i],int(t[i]),int(i in dev),d.players[i],d.hard[i],d.stats[i]['total'],
            d.stats[i]["hard_poor_loss"],round(np.exp(beta*q[i]),6),d.ruler[i],before[i].max(),
            max(points(x[i:i+1],iv[i:i+1],0.)[0].max(),before[i,[5,7]].max()) if t[i] else before[i].max(),
            scores[i].max()] for i in np.flatnonzero(q>0.)])
    report["earlier_examples"]={d.c.titles[i]:v[i].tolist() for i in d.examples}

    bands, checks = [], []
    for k, data in (("I",before),("J",scores)):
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
    write(OUT/"high-support.tsv",["md5","title","players","HARD","source","ruler","I","J","I_error","J_error"],
          [[d.keys[i],d.c.titles[i],d.players[i],d.hard[i],"timed" if t[i] else "summary",
            d.ruler[i],before[i].max(),scores[i].max(),round(before[i].max()-d.ruler[i],2),
            round(scores[i].max()-d.ruler[i],2)] for i in np.flatnonzero(d.high)])
    # Separately extrapolate the frozen upper reference to 26.xx. Do not
    # silently change the existing population or use this extension to fit.
    upper=np.flatnonzero((d.hard>=26)&(d.hard<27))
    extrap=reference(d.hard[upper])
    write(OUT/"upper26.tsv",["md5","title","players","HARD","extrapolated","I","J","I_error","J_error"],
        [[d.keys[i],d.c.titles[i],d.players[i],d.hard[i],round(y,2),before[i].max(),scores[i].max(),
          round(before[i].max()-y,2),round(scores[i].max()-y,2)] for i,y in zip(upper,extrap)])
    report["upper26_extrapolated"]={}
    for k,data in (("I",before),("J",scores)):
        e=abs(data[upper].max(1)-extrap)[d.players[upper]>=1000]
        report["upper26_extrapolated"][k]=dict(n=len(e),median=round(float(np.median(e)),2),
                                                beyond100=int(sum(e>100)))
    (OUT/"summary.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
