"""How stable are the apparent wins? Measure margins and group-paired uncertainty."""
import csv
import gzip
import json
import numpy as np
from scipy.stats import spearmanr

from audit_k import HERE, OUT, NAMES, Study, write
from timeline_k import originals, gathered
from price_k import development


def read(name):
    path=OUT/name
    with (gzip.open(path,"rt") if path.suffix==".gz" else path.open()) as f:
        return list(csv.DictReader(f,delimiter="\t"))


def margins(d):
    speed={r["md5"]:r for r in read("speed.tsv.gz")}
    known=[r for r in read("judgments.tsv") if r["primary"]]
    rows=[]
    counts={}
    for model in ("J","K","J_cv","K_cv"):
        observed=[]
        for row in known:
            md=row["md5"]
            i=d.index[md]
            p,s=d.p[i],d.s[i]
            z=np.array([float(row[model+"_"+a]) for a in NAMES])
            strong=z>=.8*z.max()
            gap=z[p].max()-z[~p].max()
            weakest=z[p].min()-.8*z.max()
            assert NAMES[z.argmax()]==row[model]
            weak="+".join(np.array(NAMES)[p&~strong])
            other="+".join(np.array(NAMES)[strong&~(s|p)])
            off=[]
            if model=="K":
                off=[speed[md][col] for col in ("slow","fast") if speed[md][col] not in row["primary"].split("+")]
            observed.append([gap<=10.,gap<=0.,weakest<0.,bool(other),bool(off)])
            rows.append([model,row["id"],md,d.c.titles[i],row["primary"],row["secondary"],
                         NAMES[z.argmax()],round(gap,2),round(weakest,2),weak,other,"+".join(off),int(sum(strong&~(s|p)))])
        assert len(observed)==97
        counts[model]=dict(zip(("lead_at_most_10","nonpositive","missing","unlisted","wrong_under_speed"),
                               map(int,np.sum(observed,0))))
        if model!="K":
            counts[model].pop("wrong_under_speed")
    write(OUT/"margins.tsv",["model","id","md5","title","primary","secondary","winner","lead_over_non_primary",
          "weakest_primary_over_80pct","missing","unlisted","wrong_at_either_speed","n_unlisted"],rows)
    return counts


def intervals(d):
    rows=read("high-support.tsv")
    rng=np.random.default_rng(20261203)
    out={}
    for name,keep in (("all",lambda row:True),("reserved",lambda row:int(row["separate_reserved"])),
                      ("gaps",lambda row:int(row["gap"])),("new_not_fit",lambda row:not (int(row["K_fit"]) or int(row["original"])))):
        sample=[row for row in rows if keep(row)]
        family=np.array([d.c.family[d.index[r["md5"]]] for r in sample])
        left,right=(abs(np.array([float(r[k])-float(r["target"]) for r in sample])) for k in ("J","K"))
        unique,inv=np.unique(family,return_inverse=True)
        agg=np.array([np.bincount(inv,weights=a) for a in (np.ones(len(left)),right-left,
                      (right>100).astype(float)-(left>100))]).T
        # All charts in a song family are drawn together in each resample.
        draws=[]
        for _ in range(20):
            chosen=rng.integers(0,len(unique),size=(200,len(unique)))
            totals=agg[chosen].sum(1)
            draws.append(totals[:,1:]/totals[:,:1])
        lo,hi=np.quantile(np.concatenate(draws),[.025,.975],axis=0)
        mid=agg.sum(0)[1:]/len(left)
        out[name]=dict(n=len(left),families=len(unique),mean_abs_delta=np.round([mid[0],lo[0],hi[0]],2).tolist(),
                       beyond100_pct_point_delta=np.round([mid[1]*100,lo[1]*100,hi[1]*100],2).tolist())
    return out


def novelty(events):
    hits=[(t,k) for t,k,_ in events if k]
    times,masks=np.array(hits,dtype=np.int64).T
    dt=np.maximum(1,np.diff(times))
    ratio=np.clip(np.rint(6.*np.log2(dt[1:]/dt[:-1])),-48,48).astype(np.int64)
    symbols=masks[2:]*100+ratio
    out=[]
    # Exact token windows, no hash collisions. Inspect only: these values
    # never enter the native model or influence the reference scale.
    for n in (1,2,3,5,8,12,16):
        if len(symbols)<n:
            out.append(1.)
            continue
        window=np.ascontiguousarray(np.lib.stride_tricks.sliding_window_view(symbols,n))
        out.append(len(np.unique(window.view(np.dtype((np.void,window.dtype.itemsize*n)))))/len(window))
    return out


def memory(d):
    samples={r["md5"]:("original",float(r["K_error"])) for r in read("held-errors.tsv")}
    dev=development(d)
    for row in read("high-support.tsv"):
        if dev[d.index[row["md5"]]]:
            samples[row["md5"]]=("development",float(row["K_cv"])-float(row["target"]))
    out=[]
    for stream in (originals(d),gathered(d)):
        for md,(_,events) in stream:
            if md not in samples:
                continue
            i=d.index[md]
            group,error=samples[md]
            out.append([group,d.votes.get(i,["-"])[0],md,d.c.titles[i],round(error,3),*np.round(novelty(events),6)])
    assert len(out)==645
    sizes=(1,2,3,5,8,12,16)
    write(OUT/"repeats.tsv",["population","id","md5","title","signed_error",*("unique_"+str(n) for n in sizes)],out)
    results={}
    for group in ("original","development"):
        values=np.array([item[4:] for item in out if item[0]==group])
        results[group]={str(n):round(float(spearmanr(values[:,0],values[:,j+1]).statistic),4) for j,n in enumerate(sizes)}
    return results


if __name__=="__main__":
    d=Study()
    result=dict(margins=margins(d),bootstrap=intervals(d),memory=memory(d))
    (OUT/"diagnostics.json").write_text(json.dumps(result,indent=2)+"\n")
    print(result)
