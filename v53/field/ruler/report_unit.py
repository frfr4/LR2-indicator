"""Report the absolute scale without training another winner classifier."""
import csv
import gzip
import json
from pathlib import Path
import sys

import numpy as np
from ruler_l import load, learn, transform, OUT, L, Study, PRIMARY, development, timed
from catalog_unit import create
from cohort_l import write, NAMES, panels, blind, select
from report_l import joined, panel
from audit_k import keyed
from report_k import roles
from verify import strong
from evaluate_g import reference
from timeline_k import cohorts, timed as earlier


def compare(d,scores,out=OUT):
    extra=cohorts(d)[1]
    reserved=extra&(d.c.split=="reserved")&d.other&~np.isin(d.c.family,d.c.family[earlier(d)&~extra])
    assert reserved.sum()==153
    target=d.ruler.copy()
    upper=(d.hard>=26)&(d.hard<27)
    target[upper]=reference(d.hard[upper])
    subsets=[("main",d.high),("training",development(d)),("outside",d.high&~development(d)),
             ("reserved",reserved),("upper_extrapolated",upper&(d.players>=1000))]
    rows=[]
    for name,sel in subsets:
        row=[name,int(sel.sum())]
        for y in scores.values():
            err=abs(y[sel].max(1)-target[sel])
            row.extend([*np.round([np.median(err),np.mean(err),np.quantile(err,.90)],3),int(sum(err>100))])
        rows.append(row)
    write(out/"comparison.tsv",["set","n",*(n+"_"+metric for n in scores
        for metric in ["median","mae","p90","beyond100"])],rows)
    levels=[]
    for band in range(3,27):
        use=(d.hard>=band)&(d.hard<band+1)
        for label,s in (("all",use),("1000+",use&(d.players>=1000))):
            for name,m in scores.items():
                sub=m[s]
                err=sub.max(1)-target[s]
                assert len(err)>0 and np.isfinite(err).all()
                levels.append([band,label,"extrapolated" if band==26 else "anchored",name,
                    int(s.sum()),*np.bincount(sub[:,PRIMARY].argmax(1),minlength=6),
                    *np.round([np.median(err),np.median(abs(err)),np.mean(abs(err)),
                               np.quantile(abs(err),.9)],3),int(sum(abs(err)>100))])
    write(out/"bands.tsv",["HARD","players","ruler","version","charts",*NAMES,
          "median_bias","median","mae","p90","beyond100"],levels)


def review(d,z,model,out=OUT,version="L1",display=transform):
    cv=z.copy()
    with (L/"judgments.tsv").open() as f:
        for row in csv.DictReader(f,delimiter="\t"):
            i=d.index[row["md5"]]
            original=np.array([float(row["L_cv_"+name]) for name in NAMES])
            cv[i]=display(original,model).round(2)
            assert cv[i].argmax()==original.argmax()
    rows=[]
    for i in d.reviewed:
        code,p,s,note=d.votes[i]
        rows.append([code,d.keys[i],"+".join(p),"+".join(s),note,NAMES[z[i].argmax()],
                     NAMES[cv[i].argmax()],strong(z[i]),strong(cv[i]),*z[i],*cv[i]])
    write(out/"judgments.tsv",["id","md5","primary","secondary","memo",version,version+"_cv","strong","strong_cv",
        *NAMES,*("cv_"+a for a in NAMES)],sorted(rows))
    return {version:roles(d,z),version+"_cv":roles(d,cv)}


def activity(d,k,l,z,obs,out=OUT):
    single=(d.tags.sum(1)==1)&~panels(d)[0]
    use=blind(d)&select(d)&single
    primary=panel(d,k,z,"final_solo",use,d.tags)
    assert primary[:6]==["final_solo",363,244,285,337,351]
    records=[]
    for i in np.flatnonzero(use):
        expected=d.tags[i].argmax()
        winner=z[i].argmax()
        if winner==expected:
            continue
        records.append([d.keys[i],d.c.titles[i],d.c.family[i],NAMES[expected],NAMES[winner],
            int(k[i].argmax()==expected),round(float(z[i,winner]-z[i,expected]),2),
            1+int(sum(z[i]>z[i,expected])),strong(z[i]),*z[i],*np.round(obs[i],3)])
    write(out/"disagreements.tsv",["md5","title","family","table","winner","new_loss","gap",
        "expected_rank","strong",*NAMES,"linked_jumps","three_way_split","two_hit_stop"],
        sorted(records,key=lambda r:(-r[5],r[3],-r[6])))
    assert (len(records),sum(r[5] for r in records))==(67,6)
    np.testing.assert_array_equal(l.argmax(1),z.argmax(1))
    return primary


def check_speed(d,model,path,display=transform):
    with gzip.open(L/"speed.tsv.gz","rt") as f:
        times=keyed(f.read().splitlines()[1:])
    old=np.array(list(times.values()),float).reshape(-1,3,6)
    after=display(old,model).round(2)
    if path:
        raw=keyed(Path(path).read_text().splitlines())
        assert set(raw)==set(times)
        game=np.array([raw[md] for md in times],float).reshape(-1,4,6)
        np.testing.assert_array_equal(game[:,0],game[:,1])
        np.testing.assert_array_equal(game[:,[0,2,3]],after)
    speed=after[:,2].max(1)-after[:,1].max(1)
    return {"slower_peak_higher":int(sum(speed<0)),"min_delta":round(float(speed.min()),2),
            "winner_changed":int((after[:,1:].argmax(2)!=after[:,0].argmax(1)[:,None]).any(1).sum())}


def report(speed=None,out=OUT,version="L1",build=create,display=transform):
    d=Study()
    _,l=load(d)
    y,digest=build(d)
    g,c=learn(d)
    model=(g,np.round(c,12))
    k=l.copy()
    ids=np.flatnonzero(timed(d))
    with gzip.open(L/"motions.tsv.gz","rt") as f:
        rows=keyed(f.read().splitlines()[1:])
    assert list(rows)==[d.keys[i] for i in ids]
    data=np.array(list(rows.values()),float)
    k[np.ix_(ids,PRIMARY)]=data[:,4:]
    obs=np.zeros((len(k),3))
    obs[ids]=data[:,:3]
    compare(d,{"K":k,"L":l,version:y},out)
    z=y[:,PRIMARY]
    result=dict(rows=len(y),timed=len(ids),catalog_sha256=digest,
        roles=review(d,z,model,out,version,display),panel=activity(d,k[:,PRIMARY],l[:,PRIMARY],z,obs,out),
        speed=check_speed(d,model,speed,display))
    (out/"summary.json").write_text(json.dumps(result,indent=2)+"\n")
    print(result["speed"],result["panel"])


if __name__=="__main__":
    report(*sys.argv[1:])
