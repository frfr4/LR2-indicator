"""Test chart-only lamp estimates against archived best lamps, holding out whole song families."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from scipy.special import expit
from cohort import Cohort, REPO, keyed

OBS = "46c151f5536f8c0e2ca2702003e229a712e81bfb3df81bd26e0a7018d08db945"
OFFICIAL = "d351121265bb0f726811b85f6c0054cc9199f15de625436648a61a95f943fbb7"
MAPPING = "9c7fb867cf4b4403a082b1124cbab6b95a0929155e3b7175569747c5725fa737"


def checked(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"unexpected input {path}")
    return data


def official_entries(path):
    return {r["md5"]: r for r in json.loads(checked(path, OFFICIAL)) if r["entryType"] == "chart"}


def flags():
    with ZipFile(REPO/"v47/data.zip") as z:
        path, = [n for n in z.namelist() if n.endswith("selection-v47.tsv")]
        return {k: int(v[4]) for k,v in keyed(z.read(path).decode().splitlines()).items()}


def errors(c, records, out):
    rules = flags()
    detail = []
    for i,k in enumerate(c.keys):
        if k not in records:
            continue
        for col, name in ((12,"easy"), (11,"hard")):
            truth = records[k]["clearDifficultyStarRatings"][name]
            if truth is None or (name == "easy" and rules.get(k,0)&8):
                continue
            est = c.base[i,col]
            cents = abs(round(100*est)-round(100*truth))
            band = "25-28" if 25 <= truth <= 28 else "below25" if truth < 25 else "above28"
            detail.append([k, c.titles[i], name, band, c.reference.get(k,{}).get("group","unassigned"),
                           truth,est,cents/100, (int(cents < (20 if band == "25-28" else 30)) if band != "above28" else "")])
    with (out/"lamp-errors.csv").open("w", encoding="utf8", newline="") as f:
        w=csv.writer(f);w.writerow(["md5","title","lamp","band","v52_split","official","chart_only","error","inside_strict_tolerance"]);w.writerows(detail)
    with (out/"lamp-error-summary.csv").open("w",encoding="utf8",newline="") as f:
        w=csv.writer(f);w.writerow(["sample","lamp","band","count","mean","median","p90","p95","max","inside_strict_tolerance"])
        for sample in ("all","held-out"):
            for lamp in ("easy","hard"):
                for band in ("below25","25-28","above28"):
                    rows=[r for r in detail if r[2:4]==[lamp,band] and (sample=="all" or r[4]==sample)]
                    if not rows:continue
                    v=np.array([r[-2] for r in rows])
                    w.writerow([sample,lamp,band,len(v),*np.round([v.mean(), *np.quantile(v,[.5,.9,.95,1])],4),(sum(r[-1] for r in rows) if band != "above28" else "")])


def latent(star, mapping):
    # Linear continuation matches Walkure's conversion outside the 1..25 knots.
    center=np.interp(star,np.arange(1,26),mapping)
    return center + np.minimum(star-1,0)*(mapping[1]-mapping[0]) + np.maximum(star-25,0)*(mapping[-1]-mapping[-2])


def player_check(c, records, mapping, artifact, out):
    with ZipFile(io.BytesIO(checked(artifact,OBS))) as z:
        meta=json.loads(z.read("counts.json"))
        obs=np.load(io.BytesIO(z.read("observations.npz")))
    ids=obs["md5"]; user=obs["u"]; item=obs["i"]; lamp=obs["lamp"]
    assert len(item)==meta["matched_rows"]==10383721 and user.max()+1==meta["players"]==73920
    catalog=dict(zip(c.keys,range(len(c.keys))))
    rules=flags()
    take=np.array([k in catalog and k in records for k in ids])[item]
    user,item,lamp=user[take],item[take],lamp[take]
    family_fold={k:int(hashlib.sha256(f.encode()).hexdigest()[:8],16)%5 for k,f in zip(c.keys,c.family)}
    folds=np.array([family_fold.get(k,-1) for k in ids]); nusers=meta["players"]
    report={"archive_rows":meta["matched_rows"],"archive_players":nusers,"joined_rows":len(item),"gauges":{}}
    with (out/"player-chart-check.csv").open("w",encoding="utf8",newline="") as f:
        w=csv.writer(f);w.writerow(["md5","lamp","fold","records","observed_successes","chart_expected","official_expected","chart_brier","official_brier"])
        for name,threshold,column in (("easy",2,12),("hard",4,11)):
            usable=np.array([k in catalog and k in records and records[k]["clearDifficultyStarRatings"][name] is not None and
                             not (name=="easy" and rules.get(k,0)&8) for k in ids])
            a=np.array([records[k]["chartDiscrimination"] if k in records else 0. for k in ids])
            b=np.array([records[k]["clearDifficulty"][name] if k in records else 0. for k in ids])
            pred=latent(np.array([c.base[catalog[k],column] if k in catalog else 0. for k in ids]),mapping)
            good=usable[item];u=user[good];j=item[good];y=(lamp[good]>=threshold)
            group=folds[j]; totals=np.zeros((6,len(ids))); covered=np.zeros(nusers,bool)
            # Ability for each record depends only on that player's records in other families.
            for fold in range(5):
                tr=group!=fold;ut,it,yt=u[tr],j[tr],y[tr]
                count=np.bincount(ut,minlength=nusers)
                strength=np.zeros(nusers)
                for _ in range(8):
                    grad=-.7*strength; info=np.full(nusers,.7)
                    for start in range(0,len(ut),250000):
                        s=slice(start,start+250000);users=ut[s];slope=a[it[s]]
                        p=expit(slope*(strength[users]-b[it[s]]))
                        grad+=np.bincount(users,weights=slope*(yt[s]-p),minlength=nusers)
                        info+=np.bincount(users,weights=slope*slope*p*(1-p),minlength=nusers)
                    strength+=np.clip(grad/info,-1.,1.)
                test=(group==fold)&(count[u]>=8);ui,ii,yi=u[test],j[test],y[test]
                covered[ui]=True
                chart=expit(a[ii]*(strength[ui]-pred[ii])); official=expit(a[ii]*(strength[ui]-b[ii]))
                for slot,values in enumerate((np.ones(len(ii)),yi,chart,official,(chart-yi)**2,(official-yi)**2)):
                    totals[slot]+=np.bincount(ii,weights=values,minlength=len(ids))
            n=totals[0];observed=n>0
            for h in np.flatnonzero(observed):
                w.writerow([ids[h],name,folds[h],int(n[h]),int(totals[1,h]),*np.round(totals[2:4,h],4),*np.round(totals[4:6,h]/n[h],6)])
            report["gauges"][name]=dict(records=int(n.sum()),players=int(covered.sum()),charts=int(observed.sum()),
                observed_successes=int(totals[1].sum()),chart_brier=round(totals[4].sum()/n.sum(),6),
                official_brier=round(totals[5].sum()/n.sum(),6))
    (out/"player-summary.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("entries","mapping","observations","out"):p.add_argument(arg,type=Path)
    args=p.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    c=Cohort();records=official_entries(args.entries)
    errors(c,records,args.out)
    player_check(c,records,np.array(json.loads(checked(args.mapping,MAPPING))),args.observations,args.out)
