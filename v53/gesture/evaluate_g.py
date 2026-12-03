"""Recompute each mode, including a counterfactual where order is unavailable."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

from sklearn.model_selection import GroupKFold

from inspect_motion import HERE, F
from inputs import NAMES, PRIMARY, Study, keyed, write
from exercises import drills
from pressure_scale import model_for, provisional, provisional_checks
from learn import fit, apply
from verify import assess, strong, scale_error


def reference(hard):
    # Same extrapolation as risk/audit.reference above the last anchor.
    nodes=np.loadtxt(HERE.parent/"research/results/scale-reference.csv",delimiter=",",skiprows=1)
    (lo,a),(hi,b)=nodes[-2:,:2]
    assert np.all(hard>hi)
    return b+(hard-hi)*(b-a)/(hi-lo)

OUT = HERE/"results"


def held_families(d,x,drill):
    r=d.reviewed
    full=np.zeros((len(r),6))
    masked=np.zeros_like(full)
    folds=np.zeros(len(r),int)
    features=provisional(d,x[:,:,:40])
    for j,(tr,te) in enumerate(GroupKFold(5).split(r,groups=d.c.family[r])):
        learn,test=r[tr],r[te]
        assert not set(d.c.family[learn]) & set(d.c.family[test])
        full[te]=apply(x[test],fit(d,x,learn,drill))
        _,summary=model_for(d,features,learn)
        masked[te]=summary[test]
        masked[te,5]=full[te,5]
        folds[te]=j
    return full,masked,folds


def previous(d):
    with gzip.open(F/"results/charts-v53f.tsv.gz","rt") as f:
        old=keyed(f.read().splitlines())
    assert list(old)==d.keys
    return np.array([old[md][:8] for md in d.keys],float)


def held_units(d,x,before,scores):
    ids,a,b=provisional_checks(d,x)
    records=[]
    for name,source,keys in (("F",before,a),("G",scores,b)):
        eight=source[ids].copy()
        eight[:,:5]=keys[:,:5]
        delta=eight.max(1)-d.ruler[ids]
        records.append((name,dict(n=len(ids),median=round(float(np.median(abs(delta))),2),
                        beyond100=int(sum(abs(delta)>100)))))
    return dict(records)


def main(features, replay, direct=None):
    OUT.mkdir(exist_ok=True)
    d = Study()
    x = d.replay(features)
    r, t = d.reviewed, d.timed
    assert x.shape == (6238,6,80) and t.sum()==249 and np.isfinite(x).all() and x.min()>=0
    drills_x = drills(features)
    live = fit(d,x,r,drills_x)
    predictions = apply(x, live)
    np.testing.assert_array_equal(d.replay(replay).squeeze(2), predictions)
    if direct:
        bms = keyed(Path(direct).read_text().splitlines())
        assert bms.keys() == d.events.keys()
        for k in bms:
            np.testing.assert_array_equal(predictions[d.index[k]],np.array(bms[k],float),err_msg=k)
    before=previous(d)
    original,estimated=model_for(d,provisional(d,x[:,:,:40]),r)
    np.testing.assert_array_equal(original[~t,:5],before[~t,:5])
    # Every source has the same deck inputs. Discard provisional scratch.
    estimated[:,5] = predictions[:,5]
    np.testing.assert_array_equal(predictions[:,5] > 0, x[:,5,0] > 0)
    scores = d.e.copy()
    scores[:,PRIMARY] = np.where(t[:,None], predictions, estimated)
    np.testing.assert_array_equal(scores[:,6], predictions[:,5])
    np.testing.assert_array_equal(scores[:,[5,7]], d.e[:,[5,7]])
    assert np.isfinite(scores).all() and scores.min()>=0.
    body = []
    for md,row,timed in zip(d.keys,scores,t):
        values = d.catalog[md]
        mode = "timed" if timed else "summary"
        assert values[-1]==mode
        body.append("\t".join([md, *(f"{v:.2f}" for v in row), *values[8:]])+"\n")
    encoded = "".join(body).encode()
    assert len(body)==6238 and all(len(row.split())==15 for row in body)
    (OUT/"charts-v53g.tsv.gz").write_bytes(gzip.compress(encoded,mtime=0))
    report = dict(rows=len(scores),timed=int(t.sum()),catalog_sha256=hashlib.sha256(encoded).hexdigest())
    report["high_support"] = {}
    for name,take in (("all",d.high),("timed",d.high&t),("summary",d.high&~t),
                      ("reserved_other",d.high&d.other&(d.c.split=="reserved"))):
        report["high_support"][name] = {k:scale_error(d,a,take) for k,a in (("F",before),("G",scores))}
    print(report["high_support"],flush=True)
    report["high_support"]["summary_development_cv"]=held_units(d,x,before,scores)
    cv,masked,fold=held_families(d,x,drills_x)
    prior = keyed((F/"results/judgments.tsv").read_text().splitlines()[1:])
    # The reference predictions are held-out scores saved by F.
    old = np.array([prior[d.votes[i][0]][21:27] for i in r],float)
    assert all(prior[d.votes[i][0]][0] == d.keys[i] and int(prior[d.votes[i][0]][4])==fold[j]
               for j,i in enumerate(r))
    views = {"F":before[r][:,PRIMARY], "G":predictions[r], "F_group_cv":old, "G_group_cv":cv,
             "G_summary_cv":masked}
    for name,values in views.items():
        report[name] = assess(d,values,r)
        print(name,report[name],flush=True)
    assert report["F_group_cv"]["winner"] == 74
    rows = []
    for j,i in enumerate(r):
        code,p,s,note = d.votes[i]
        vals = [mat[j] for mat in views.values()]
        rows.append([code,d.keys[i],"+".join(p),"+".join(s),note,fold[j],
                     *(NAMES[v.argmax()] for v in vals),*(strong(v) for v in vals),*predictions[i],*cv[j]])
    write(OUT/"judgments.tsv",["id","md5","primary","secondary","memo","fold",*views,
          *(name+"_strong" for name in views),*NAMES,*("cv_"+a for a in NAMES)],rows)
    bands, checks = [], []
    for k, data in (("F",before),("G",scores)):
        six = data[:,PRIMARY]
        for grade in range(3,27):
            take = (d.hard>=grade)&(d.hard<grade+1)
            for pop,mask in (("all",take),("1000+",take&(d.players>=1000))):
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
    write(OUT/"high-support.tsv",["md5","title","players","HARD","source","ruler","F","G","F_error","G_error"],
          [[d.keys[i],d.c.titles[i],d.players[i],d.hard[i],"timed" if t[i] else "summary",
            d.ruler[i],before[i].max(),scores[i].max(),round(before[i].max()-d.ruler[i],2),
            round(scores[i].max()-d.ruler[i],2)] for i in np.flatnonzero(d.high)])
    # Separately extrapolate the frozen upper reference to 26.xx. Do not
    # silently change the existing population or use this extension to fit.
    upper=np.flatnonzero((d.hard>=26)&(d.hard<27))
    extrap=reference(d.hard[upper])
    write(OUT/"upper26.tsv",["md5","title","players","HARD","extrapolated","F","G","F_error","G_error"],
        [[d.keys[i],d.c.titles[i],d.players[i],d.hard[i],round(y,2),before[i].max(),scores[i].max(),
          round(before[i].max()-y,2),round(scores[i].max()-y,2)] for i,y in zip(upper,extrap)])
    report["upper26_extrapolated"]={}
    for k,data in (("F",before),("G",scores)):
        e=abs(data[upper].max(1)-extrap)[d.players[upper]>=1000]
        report["upper26_extrapolated"][k]=dict(n=len(e),median=round(float(np.median(e)),2),
                                                beyond100=int(sum(e>100)))
    (OUT/"summary.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
