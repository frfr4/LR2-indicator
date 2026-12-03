"""Compare identical chronological inputs, cached summaries and family-held scores."""
import csv
import gzip
import json
import sys
from pathlib import Path
import numpy as np
from audit_k import HERE, OUT, J, NAMES, PRIMARY, Study, previous, write, keyed
from audit_j import retained
from timeline_k import timed, cohorts
from price_k import moves, points, development
from catalog_k import catalog
from scale_j import cost
from calibrate import cohort
from verify import assess, scale_error, strong
from evaluate_g import reference


def roles(d,z):
    r=d.reviewed
    report=assess(d,z[r],r)
    main=d.p[r]
    allowed=main | d.s[r]
    sure=main.any(1)
    high=z[r]>=.8*z[r].max(1,keepdims=True)
    report["within_roles"]=int(sum(sure & (main<=high).all(1) & (high<=allowed).all(1)))
    report["unlisted"]=dict(zip(NAMES,map(int,(high&~allowed&sure[:,None]).sum(0))))
    return report


def compare(d,table,mask):
    result={name:scale_error(d,z,mask) for name,z in table.items()}
    left,right=(abs(table[k][mask].max(1)-d.ruler[mask]) for k in ("J","K"))
    result.update(closer=int(sum(right<left)),farther=int(sum(right>left)),equal=int(sum(right==left)),
                  returned=int(sum((left>100)&(right<=100))),new=int(sum((left<=100)&(right>100))))
    return result


def speed(d,table,source):
    raw=keyed(Path(source).read_text().splitlines())
    ids=np.array([d.index[md] for md in raw])
    assert set(ids)==set(np.flatnonzero(timed(d)))
    data=np.array(list(raw.values()),float).reshape(-1,4,6)
    assert np.isfinite(data).all() and data.min()>=0.
    native=data[:,0]
    np.testing.assert_array_equal(native,data[:,1])
    np.testing.assert_array_equal(native,table[ids][:,PRIMARY])
    shifted=data[:,2:]
    delta=abs(shifted-native[:,None])
    faster=shifted[:,1].max(1)-shifted[:,0].max(1)
    assert (faster>=0.).all()
    change=(shifted.argmax(2)!=native.argmax(1)[:,None])
    write(OUT/"speed.tsv.gz",["md5","id","title","original","slow","fast","max_change","axis",
          *(label+"_"+a for label in ("base","slow","fast") for a in NAMES)],
          [[d.keys[i],d.votes.get(i,["-"])[0],d.c.titles[i],
            *(NAMES[n] for n in data[l,[0,2,3]].argmax(1)),round(delta[l].max(),2),
            NAMES[delta[l].max(0).argmax()],*data[l,[0,2,3]].ravel()]
            for l in np.argsort(-delta.max((1,2))) for i in [ids[l]]])
    return dict(n=len(ids),mirror_equal=len(ids),faster_lower=int(sum(faster<0)),
                minimum_gain=round(float(faster.min()),2),winner_changes=change.sum(0).tolist(),
                any_change=int(change.any(1).sum()),original249=int(change[d.timed[ids]].any(1).sum()),
                largest_per_axis=np.round(delta.max((0,1)),2).tolist())


def player_pairs(d,table):
    path=HERE.parent/"risk/results/matched-players.tsv.gz"
    with gzip.open(path,"rt") as f:
        sample=[row for row in csv.DictReader(f,delimiter="\t") if row["lamp"]=="hard"
                and row["population"]=="1000_players_each" and float(row["cost_factor"])==1.5]
    rows=[]
    for r in sample:
        i,j=(d.index[r[k]] for k in ("costly","comparison"))
        rows.append([d.keys[i],d.keys[j],r["shared_players"],r["costly_only_clear"],
                     r["comparison_only_clear"],d.hard[i],d.hard[j],
                     *(round(z[i].max()-z[j].max(),2) for z in table.values())])
    write(OUT/"paired-risk.tsv",["costly","comparison","shared","costly_only","comparison_only",
          "costly_HARD","comparison_HARD",*(k+"_gap" for k in table)],rows)
    counts=np.array([r[2:5] for r in rows],int)
    observed=counts[:,2]-counts[:,1]
    result=dict(n=len(rows),counts=counts.sum(0).tolist(),decisive=int(sum(observed!=0)))
    for pos,name in enumerate(table):
        result[name]=int(sum(observed*np.array([r[7+pos] for r in rows])>0))
    return result


def retained_speed(d,table):
    # Never emulate the mirror test when no BMS originals are available.
    with gzip.open(OUT/"speed.tsv.gz","rt") as f:
        saved=list(csv.DictReader(f,delimiter="\t"))
    assert len(saved)==1188 and {row["md5"] for row in saved}==set(np.array(d.keys)[timed(d)])
    for row in saved:
        expected=table[d.index[row["md5"]],PRIMARY]
        np.testing.assert_array_equal([float(row["base_"+axis]) for axis in NAMES],expected)
    print("Verified saved baselines. Reusing the recorded mirror and speed tests.")
    return json.loads((OUT/"summary.json").read_text())["speed"]


def main(data_path,speed_path=None):
    d=Study()
    a=np.load(data_path)
    ids,x,price,cv,split,eligible=(a[k] for k in ("ids","x","price","price_cv","split","eligible"))
    t=timed(d)
    np.testing.assert_array_equal(ids,np.flatnonzero(t))
    assert t.sum()==1188 and np.all(t[d.high])
    cached=previous(d)[0]
    def table(z):
        out=cached.copy()
        out[np.ix_(ids,PRIMARY)]=z
        return out
    j=a["j"]
    original=table(j[ids])
    k=table(a["k"])
    sha=catalog(d,k)
    full={"cached_J":cached,"J":original,"K":k}
    held_j=a["folded"]
    motion=moves(x,held_j[ids])
    held=table(points(motion,cv))
    base=table(held_j[ids])
    cv_table={"J":base,"K":held}
    evaluation={"J":j,"K":k[:,PRIMARY],"J_cv":held_j,"K_cv":held[:,PRIMARY]}
    report=dict(rows=len(k),timed=int(t.sum()),catalog_sha256=sha,
                roles={key:roles(d,z) for key,z in evaluation.items()})
    gaps,extra=cohorts(d)
    dev=development(d)
    seen=np.zeros(len(t),bool)
    seen[cohort(d)]=True
    reserved=d.c.split=="reserved"
    separate=extra & reserved & d.other & ~np.isin(d.c.family,d.c.family[t & ~extra])
    assert not (seen & separate).any() and not np.isin(d.c.family[separate],d.c.family[dev]).any()
    masks={"all":d.high,"original":d.high&d.timed,"added":d.high&~d.timed,
           "gaps":gaps&d.high,"gaps_without_old_scale":gaps&d.high&~seen,
           "new_reserved":extra&reserved,"separate_reserved":separate,
           "added_outside_fit":d.high&~d.timed&~dev,"fit":dev,
           "risk":d.high&(cost(d)>0)}
    report["native"]={key:compare(d,full,m) for key,m in masks.items()}
    report["folds"]={key:compare(d,cv_table,m) for key,m in
        {"original":eligible,"reviewed":eligible&~d.other,"development":dev}.items()}
    report["paired"]=player_pairs(d,full)
    report["speed"]=speed(d,k,speed_path) if speed_path else retained_speed(d,k)
    rows=[]
    for i in d.reviewed:
        code,p,s,note=d.votes[i]
        z=[view[i] for view in evaluation.values()]
        rows.append([code,d.keys[i],"+".join(p),"+".join(s),note,split[i],
                     *(NAMES[row.argmax()] for row in z),*(strong(row) for row in z),
                     *(n for row in z for n in row)])
    write(OUT/"judgments.tsv",["id","md5","primary","secondary","memo","fold",*evaluation,
          *(name+"_strong" for name in evaluation),*(name+"_"+axis for name in evaluation for axis in NAMES)],rows)
    variants={}
    report["ablation"]={}
    for name in ("single","cycle","alternating","stream","release","exchange","wrist","unit"):
        z=points(moves(x,held_j[ids],omit=name),np.ones_like(cv) if name=="unit" else cv)
        v=table(z)
        variants[name]=v
        report["ablation"][name]=dict(roles=roles(d,v[:,PRIMARY]),scale=scale_error(d,v,eligible))
    write(OUT/"held-errors.tsv",["md5","id","title","HARD","players","target","J","K","J_error","K_error",
           "axis",*("without_"+name for name in variants)],
          [[d.keys[i],d.votes.get(i,["-"])[0],d.c.titles[i],d.hard[i],d.players[i],d.ruler[i],
            base[i].max(),held[i].max(),round(base[i].max()-d.ruler[i],3),round(held[i].max()-d.ruler[i],3),
            NAMES[held[i,PRIMARY].argmax()],*(v[i].max() for v in variants.values())]
           for i in sorted(np.flatnonzero(eligible),key=lambda i:-abs(held[i].max()-d.ruler[i]))])
    all_prices=np.ones(len(t))
    all_prices[ids]=price
    records=retained()
    rows=[]
    for i in np.flatnonzero(d.high):
        md=d.keys[i]
        obs=records[md]
        assert int(obs["records"])<=d.players[i]
        assert int(obs["observed_successes"])<=int(d.stats[i]["observed_at_least_hard"])
        rows.append([md,d.c.titles[i],d.players[i],d.hard[i],obs["records"],obs["observed_successes"],
                     obs["official_expected"],d.stats[i]["total"],d.stats[i]["hard_poor_loss"],d.c.split[i],
                     int(d.timed[i]),int(seen[i]),int(dev[i]),int(separate[i]),int(eligible[i]),int(gaps[i]),
                     d.ruler[i],*(v[i].max() for v in full.values()),round(all_prices[i],7),
                     base[i].max(),held[i].max(),split[i],round(original[i].max()-d.ruler[i],3),
                     round(k[i].max()-d.ruler[i],3)])
    write(OUT/"high-support.tsv",["md5","title","players","HARD","fold_records","fold_clears","official_expected",
          "total","poor_loss","split","original","old_scale_fit","K_fit","separate_reserved","held177","gap",
          "target",*full,"unit","J_cv","K_cv","fold","J_error","K_error"],sorted(rows,key=lambda r:-abs(r[-1])))
    index=np.flatnonzero((d.hard>=26)&(d.hard<27))
    extrap=reference(d.hard[index])
    hi=d.players[index]>=1000
    assert hi.sum()==11 and t[index[hi]].all()
    report["upper26"]={}
    for key,v in full.items():
        err=abs(v[index].max(1)-extrap)[hi]
        report["upper26"][key]=dict(n=len(err),median=round(float(np.median(err)),2),beyond100=int(sum(err>100)))
    write(OUT/"upper26.tsv",["md5","title","players","HARD","timed","target",*full],
          [[d.keys[i],d.c.titles[i],d.players[i],d.hard[i],int(t[i]),round(target,3),
            *(v[i].max() for v in full.values())] for i,target in zip(index,extrap)])
    bands=[]
    for grade in range(3,27):
        take=(d.hard>=grade)&(d.hard<grade+1)
        for pop,m in (("all",take),("1000+",take&(d.players>=1000))):
            for name,v in full.items():
                z=v[m][:,PRIMARY]
                target=reference(d.hard[m]) if grade==26 else d.ruler[m]
                err=v[m].max(1)-target
                err=err[np.isfinite(err)]
                n=int(sum((d.timed if name=="cached_J" else t)&m))
                bands.append([grade,pop,name,len(z),n,len(err),*np.bincount(z.argmax(1),minlength=6),
                              *(np.round([np.median(err),np.median(abs(err)),np.mean(abs(err)),np.percentile(abs(err),90)],2)
                                if len(err) else [""]*4),sum(err>100),sum(err< -100)])
    write(OUT/"bands.tsv",["HARD","population","method","n","timed","with_target",*NAMES,"bias","median","mean","p90",
          "above100","below100"],bands)
    write(OUT/"signals.tsv.gz",["md5","id","unit","cv_unit","exchange","release","stream_carry","stream_energy",
          "solo_peak","solo_carry","solo_energy","dose","cadence","wrist","other_hand_carry","other_hand_energy",*("J_"+n for n in NAMES),*("K_"+n for n in NAMES)],
          [[d.keys[i],d.votes.get(i,["-"])[0],round(price[l],7),round(cv[l],7),
           *np.round([x[l,0,235],x[l,1,233],*x[l,2,234:236],*x[l,3,233:238],x[l,5,237],*x[l,3,239:241]],6),
           *j[i],*a["k"][l]] for l,i in enumerate(ids)])
    (OUT/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    print(report["roles"]["K_cv"],report["native"]["all"],report["folds"]["original"],report["speed"])


if __name__=="__main__":
    main(*sys.argv[1:])
