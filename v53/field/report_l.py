"""Report the registered endpoint, all losses, mixed cases and level errors."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from cohort_l import Study, K, OUT, NAMES, PRIMARY, select, prior, panels, blind, timed, write
from catalog_l import catalog
from audit_k import keyed
from report_k import roles
from verify import strong


def joined(row):
    return "+".join(n for n,b in zip(NAMES,row) if b)


def bootstrap(family,delta):
    # Paired, chart-weighted estimate. Draw entire families with replacement.
    _,g=np.unique(family,return_inverse=True)
    change=np.bincount(g,weights=delta)
    n=np.bincount(g)
    rng=np.random.default_rng(531203)
    take=rng.integers(len(n),size=(10000,len(n)))
    effect=change[take].sum(1)/n[take].sum(1)
    return np.round(np.quantile(100*effect,[.025,.975]),3).tolist()


def panel(d,k,l,category,keep,labels):
    ids=np.flatnonzero(keep)
    allowed=labels[ids]
    assert len(ids)>0 and allowed.any(1).all()
    result=[category,len(ids),len(set(d.c.family[ids]))]
    matches=[]
    for y in (k[ids],l[ids]):
        best=y.max(1)
        evidence=np.max(y*allowed,1)
        hit=allowed[np.arange(len(y)),y.argmax(1)]
        matches.append(hit)
        result.extend([int(hit.sum()),int(sum(evidence>=np.sort(y,axis=1)[:,-2])),
            int(sum(evidence>=.8*best)),int(np.sum((y==best[:,None]).sum(1)>1))])
    left,right=matches
    delta=right.astype(int)-left.astype(int)
    return result+[int(sum(delta>0)),int(sum(delta<0)),round(100*float(delta.mean()),3),
                   *bootstrap(d.c.family[ids],delta)]


def weak(d,k,l):
    arm,seen=panels(d)
    labels=d.tags
    new=select(d)
    final=new&blind(d)
    assert final.sum()==485
    dev=d.other & (d.c.split=="development") & (new|prior(d))
    solo=(labels.sum(1)==1)&~arm
    same=(labels&seen).any(1)
    grouped=np.zeros_like(labels)
    grouped[:,3:5]=True
    groups=[
        ("final_solo",final&solo,labels),
        ("final_solo_comment",final&solo&same,labels),
        ("final_solo_no_support",final&solo&~same,labels),
        ("final_any_table",final&labels.any(1),labels),
        ("final_multiple",final&(labels.sum(1)>1),labels),
        ("final_arm_only",final&arm&~labels.any(1),grouped),
        ("final_comment_only",final&~arm&~labels.any(1)&seen.any(1),seen),
        ("development_new_solo",dev&new&solo,labels),
        ("development_all_solo",dev&solo,labels)]
    for i,name in enumerate(NAMES):
        take=final&solo&labels[:,i]
        if take.any():
            groups.append(("final_"+name,take,labels))
    results=[panel(d,k,l,*row) for row in groups]
    write(OUT/"panels.tsv",["subset","charts","families",
        *(f"{v}_{metric}" for v in ("K","L") for metric in ("top1","top2","strong","ties")),
        "gained","lost","delta_pp","family_p025_pp","family_p975_pp"],results)
    rows=[]
    for i in np.flatnonzero(final):
        category=("single" if solo[i] else "mixed" if labels[i].any() else
                  "arm" if arm[i] else "comment")
        expected=labels[i] if labels[i].any() else grouped[i] if arm[i] else seen[i]
        pair=[k[i],l[i]]
        hit=[int(expected[v.argmax()]) for v in pair]
        rows.append([d.keys[i],d.c.titles[i],d.c.family[i],category,joined(labels[i]),int(arm[i]),
            joined(seen[i]),int(same[i]),*(NAMES[y.argmax()] for y in pair),*hit,
            hit[1]-hit[0],*(strong(y) for y in pair),*k[i],*l[i]])
    header=["md5","title","family","category","table","arm","mentioned","corroborated",
            "K","L","K_hit","L_hit","delta","K_strong","L_strong",
            *(f"{v}_{a}" for v in ("K","L") for a in NAMES)]
    write(OUT/"field.tsv",header,rows)
    write(OUT/"losses.tsv",header,[row for row in rows if row[12]<0])
    return results


def score_again(k,obs):
    # Independent implementation of the final response for Python / K folds.
    y=k.copy()
    for a,mid,cap in [(0,23.,75.),(2,20.,95.),(3,10.,175.)]:
        u=(obs[:,a,1]/mid)**10
        v=(k[:,a]/500.)**6
        evidence=u/(1.+u)*v/(1.+v)
        y[:,a]+=cap*evidence*np.tanh(np.maximum(0.,obs[:,a,2]-k[:,a])/cap)
    return y.round(2)


def reviews(d,k,l,obs):
    rows=[]
    with (K/"results/judgments.tsv").open() as f:
        base={row["md5"]:row for row in csv.DictReader(f,delimiter="\t")}
    folded=k.copy()
    for i in d.reviewed:
        prior_row=base[d.keys[i]]
        folded[i]=[float(prior_row["K_cv_"+a]) for a in NAMES]
    new=score_again(folded,obs)
    views=dict(K=k,L=l,K_cv=folded,L_cv=new)
    for i in d.reviewed:
        code,p,s,memo=d.votes[i]
        v=[y[i] for y in views.values()]
        rows.append([code,d.keys[i],"+".join(p),"+".join(s),memo,
                     *(NAMES[a.argmax()] for a in v),*(strong(a) for a in v),*np.ravel(v)])
    write(OUT/"judgments.tsv",["id","md5","primary","secondary","memo",*views,
        *(t+"_strong" for t in views),*(t+"_"+a for t in views for a in NAMES)],sorted(rows))
    return {key:roles(d,y) for key,y in views.items()}


def hard(d,k,l):
    known=(d.hard>=3)&(d.hard<27)
    assert known.sum()==1213 and not (known&~timed(d)).any()
    groups=[("all",d.high),("outside_reference",known&~np.isfinite(d.ruler))]
    # Do not substitute the rounded/extrapolated upper band for a reference.
    groups+= [(str(n),d.high & (np.floor(d.hard)==n)) for n in range(3,27)]
    rows=[]
    for name,g in groups:
        if not g.any() or not np.isfinite(d.ruler[g]).all():
            continue
        row=[name,int(g.sum())]
        for y in (k,l):
            dist=y[g].max(1)-d.ruler[g]
            err=np.abs(dist)
            row.extend([*np.round([np.median(err),np.mean(err),np.quantile(err,.90),np.mean(dist)],3),
                        int(sum(err>100))])
        rows.append(row)
    write(OUT/"levels.tsv",["HARD","n",*(v+"_"+m for v in ["K","L"]
        for m in ["median","mae","p90","bias","beyond100"])],rows)
    cols=["md5","title","HARD","players","TOTAL","target","K","L","K_error","L_error"]
    details=[]
    for i in np.flatnonzero(d.high):
        a,b=k[i].max(),l[i].max()
        details.append([d.keys[i],d.c.titles[i],d.hard[i],d.players[i],d.stats[i]["total"],
                        d.ruler[i],a,b,round(a-d.ruler[i],3),round(b-d.ruler[i],3)])
    write(OUT/"high.tsv.gz",cols,sorted(details,key=lambda r:-abs(r[-1])))
    return rows[0]


def speeds(d,ids,l,path=None):
    save=OUT/"speed.tsv.gz"
    if path:
        data=keyed(Path(path).read_text().splitlines())
        assert set(data)==set(np.array(d.keys)[ids])
        raw=np.array([data[d.keys[i]] for i in ids],float).reshape(-1,4,6)
        np.testing.assert_array_equal(raw[:,0],raw[:,1])
        assert np.isfinite(raw).all() and raw.min()>=0.
        v=raw[:,[0,2,3]]
        write(save,["md5",*(name+"_"+axis for name in ["base","slow","fast"] for axis in NAMES)],
              [[d.keys[i],*r.ravel()] for i,r in zip(ids,v)])
    else:
        with gzip.open(save,"rt") as f:
            rows=keyed(f.read().splitlines()[1:])
        v=np.array([rows[d.keys[i]] for i in ids],float).reshape(-1,3,6)
    np.testing.assert_array_equal(v[:,0],l[ids])
    moved=(v[:,1:].argmax(2)!=v[:,0].argmax(1)[:,None]).any(1)
    rising=v[:,2].max(1)-v[:,1].max(1)
    return dict(changed=int(moved.sum()),faster_lower=[d.keys[i] for i in ids[rising<0]],
                min_delta=round(float(min(rising)),2))


def main(path,speed=None):
    d=Study()
    a=np.load(path)
    ids,x=a["ids"],a["x"]
    k,l,digest=catalog(d,ids,x)
    obs=np.zeros((len(k),6,4))
    obs[ids]=x
    np.testing.assert_array_equal(score_again(x[:,:,0],x),x[:,:,3])
    old,new=k[:,PRIMARY],l[:,PRIMARY]
    report=dict(rows=len(l),timed=len(ids),catalog_sha256=digest,
        changed=int(np.sum(old.argmax(1)!=new.argmax(1))),
        panel=weak(d,old,new)[0],roles=reviews(d,old,new,obs),hard=hard(d,k,l),
        speed=speeds(d,ids,new,speed))
    write(OUT/"motions.tsv.gz",["md5","flow","split","stop","reference",*("K_"+a for a in NAMES)],
        [[d.keys[j],*x[i,[0,2,3],1],x[i,0,2],*x[i,:,0]] for i,j in enumerate(ids)])
    (OUT/"summary.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print(report["panel"],report["hard"],report["speed"])


if __name__=="__main__":
    main(*sys.argv[1:])
