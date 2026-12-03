"""Recompute each mode, including a counterfactual where order is unavailable."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

from inputs import HERE, NAMES, PRIMARY, Study, evaluate, keyed, write
from exercises import drills
from calibration import context
from train import apply, crossvalidate, provisional, train

OUT = HERE/"results"


def assess(d, scores, ids):
    result = evaluate(scores, d.p[ids], d.s[ids])
    hard26 = np.array([d.votes[i][0].startswith("26-") for i in ids])
    result["hard26"] = evaluate(scores[hard26], d.p[ids][hard26], d.s[ids][hard26])["winner"]
    return result


def scale_error(d, scores, mask):
    delta = scores[mask].max(1)-d.ruler[mask]
    return dict(n=len(delta), median=float(np.round(np.median(abs(delta)),2)),
                p90=float(np.round(np.quantile(abs(delta),.9),2)),
                above100=int(sum(delta>100)), below100=int(sum(delta< -100)),
                beyond100=int(sum(abs(delta)>100)))


def strong(row):
    return "+".join(NAMES[i] for i in np.argsort(-row) if row[i]>=.8*row.max() and row[i]>0)


def main(features, replay, direct=None):
    OUT.mkdir(exist_ok=True)
    d = Study()
    x = d.replay(features)
    r, t = d.reviewed, d.timed
    assert x.shape == (6238,6,40) and t.sum()==249 and np.isfinite(x).all() and x.min()>=0
    drills_x = drills(features)
    live = train(d,x,r,drills_x)
    predictions = apply(x, live)
    np.testing.assert_array_equal(d.replay(replay).squeeze(2), predictions)
    if direct:
        bms = keyed(Path(direct).read_text().splitlines())
        assert bms.keys() == d.events.keys()
        for k in bms:
            np.testing.assert_array_equal(predictions[d.index[k]],np.array(bms[k],float),err_msg=k)
    summary = provisional(d,x)
    approx = train(d,summary,r)
    estimated = apply(summary,approx,context(d,summary))
    # All 18 deck inputs are present even when key order is missing.
    # A single movement must give the same score in the table and in game.
    np.testing.assert_array_equal(summary[:,5], x[:,5])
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
    (OUT/"charts-v53f.tsv.gz").write_bytes(gzip.compress(encoded,mtime=0))
    report = dict(rows=len(scores),timed=int(t.sum()),catalog_sha256=hashlib.sha256(encoded).hexdigest())
    report["high_support"] = {}
    for name,take in (("all",d.high),("timed",d.high&t),("summary",d.high&~t),
                      ("reserved_other",d.high&d.other&(d.c.split=="reserved"))):
        report["high_support"][name] = {k:scale_error(d,a,take) for k,a in (("E",d.e),("F",scores))}
    print(report["high_support"],flush=True)
    cv,fold = crossvalidate(d,x,drills_x)
    masked,second_fold = crossvalidate(d,summary,None)
    np.testing.assert_array_equal(fold,second_fold)
    # Reuse only each held-out fold's scratch reading, never the training fit.
    masked[:,5] = cv[:,5]
    prior = keyed((HERE.parent/"attribution/results/judgments.tsv").read_text().splitlines()[1:])
    # Join by frozen review ID, preserving exactly the E validation scores.
    old = np.array([prior[d.votes[i][0]][17:23] for i in r],float)
    assert all(prior[d.votes[i][0]][0] == d.keys[i] and int(prior[d.votes[i][0]][4])==fold[j]
               for j,i in enumerate(r))
    views = {"E":d.e[r][:,PRIMARY], "F":predictions[r], "E_group_cv":old, "F_group_cv":cv,
             "F_summary_cv":masked}
    for name,values in views.items():
        report[name] = assess(d,values,r)
        print(name,report[name],flush=True)
    assert report["E_group_cv"]["winner"] == 83
    rows = []
    for j,i in enumerate(r):
        code,p,s,note = d.votes[i]
        vals = [mat[j] for mat in views.values()]
        rows.append([code,d.keys[i],"+".join(p),"+".join(s),note,fold[j],
                     *(NAMES[v.argmax()] for v in vals),*(strong(v) for v in vals),*predictions[i],*cv[j]])
    write(OUT/"judgments.tsv",["id","md5","primary","secondary","memo","fold",*views,
          *(name+"_strong" for name in views),*NAMES,*("cv_"+a for a in NAMES)],rows)
    bands, checks = [], []
    for k, data in (("E",d.e),("F",scores)):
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
    write(OUT/"high-support.tsv",["md5","title","players","HARD","source","ruler","E","F","E_error","F_error"],
          [[d.keys[i],d.c.titles[i],d.players[i],d.hard[i],"timed" if t[i] else "summary",
            d.ruler[i],d.e[i].max(),scores[i].max(),round(d.e[i].max()-d.ruler[i],2),
            round(scores[i].max()-d.ruler[i],2)] for i in np.flatnonzero(d.high)])
    (OUT/"summary.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
