"""Select independent human review candidates, keeping official and provisional grades distinguishable."""
import argparse
import csv
import gzip
import hashlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.stats import rankdata

HERE=Path(__file__).resolve().parent
V53=HERE.parent
sys.path.insert(0,str(V53/"research"))
from cohort import Cohort, archive_rows

AXES=("NOTES","DELAY","JACK","CHORD","SCRATCH")
KNOWN=("cbc08ef2b41334af24e7ddd8e350d7f8","901c5435b3a1a3bee3d078f265ed3d48",
       "afc2ca303065298c51f43f249e26ebff","330913db5edca6306dbd0443e351bb91")
WALKURE_SHA="d351121265bb0f726811b85f6c0054cc9199f15de625436648a61a95f943fbb7"


def rows(path):
    with gzip.open(path,"rt",encoding="utf8") as f:
        return {r["md5"]:r for r in csv.DictReader(f,delimiter="\t")}


def pool(entries):
    raw=entries.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==WALKURE_SHA
    metadata={r["md5"]:r for r in json.loads(raw) if r.get("md5")}
    catalog=rows(V53/"etterna/results/charts.tsv.gz")
    reviews=rows(V53/"compound/results/charts.tsv.gz")
    mina=rows(V53/"etterna/results/mina-reference.tsv.gz")
    support=rows(V53/"risk/results/chart-support.tsv.gz")
    titles=archive_rows("personal-titles.tsv")
    with gzip.open(V53/"etterna/results/charts-v53d.tsv.gz","rt") as f:
        estimates={md:float(v[11]) for md,*v in (line.split() for line in f)}
    c=Cohort()
    excluded={c.family[c.keys.index(md)] for md in KNOWN}
    grouped=defaultdict(list)
    for i,md in enumerate(c.keys):
        row=catalog[md]
        entry=metadata.get(md,{})
        title=entry.get("name") or titles.get(md,[""])[0] or row["title"]
        if c.family[i] in excluded or not title.strip() or "\ufffd" in title:continue
        official=float(row["hard"]) if row["hard"] else None
        hard=official if official is not None else estimates[md]
        if not 3 <= hard < 27:continue
        refs=reviews[md]
        ms=mina.get(md,{})
        values={a:float(row[a]) for a in AXES}
        peak=max(float(row["TECH"]),*values.values())
        if peak<=0:continue
        # A four-lane projection can support the keyboard proposal, never the platter.
        msd={}
        if ms:
            msd={"NOTES":max(float(ms["four_max_jumpstream"]),float(ms["four_max_handstream"])),
                 "DELAY":float(ms["four_max_stream"]),"CHORD":float(ms["four_max_chordjack"]),
                 "JACK":float(ms["four_max_jackspeed"])}
        m=c.motion[i]
        pressure=np.expm1(m[165:285]).reshape(3,8,5)[:,:,1:4].mean(axis=(0,2))
        keys=max(.01,pressure[0])
        multi=pressure[4]/keys
        common=pressure[6]/max(.001,pressure[6]+.5*pressure[7])
        signals=[multi*(1-common),(1-common)/(1+multi),
                 m[107]/max(.1,m[22])*(1-common),multi*common,
                 (m[58]+m[64]+np.sqrt(m[58]*m[76]))/max(.1,m[22])]
        tables=entry.get("difficultyTableLevels",{})
        oj=support[md]["oj"]
        grouped[math.floor(hard)].append(dict(md5=md,title=title.strip(),family=str(c.family[i]),hard=hard,
              official=official is not None,stars=tables.get("insane"),oj=oj,players=int(row["players"]),
              winner=row["candidate_first"],scores=values,peak=peak,signals=signals,
              specialist=sorted(c.labels[i]),mentions=refs["community_mentions"].split(","),
              mina=max(msd,key=msd.get) if msd and max(msd.values())>0 and list(msd.values()).count(max(msd.values()))==1 else None))
    return grouped


def choose(band,charts):
    # Compare corroborating movement measurements only against the same grade pool.
    raw=np.array([r["signals"] for r in charts])
    percentiles=np.column_stack([rankdata(raw[:,j],method="average")/len(raw) for j in range(len(AXES))])
    families=sorted({r["family"] for r in charts})
    index={f:i for i,f in enumerate(families)}
    # One chart family per band. Global matching prevents the same chart occupying two slots.
    merit=np.full((15,len(families)+15),-1.e7)
    best={}
    for i,r in enumerate(charts):
        for j,ax in enumerate(AXES):
            share=r["scores"][ax]/r["peak"]
            if r["scores"][ax]<=0 or raw[i,j]<=0:continue
            first=r["winner"]==ax
            specialist=ax in r["specialist"]
            mention=ax in r["mentions"]
            mina=r["mina"]==ax
            independent=specialist or mention or mina
            pct=float(percentiles[i,j])
            rank=1+sum(v>r["scores"][ax] for v in r["scores"].values())
            # Explicit registration / community description can justify challenging D.
            if first:
                tier=0 if r["official"] else 2
            elif independent and rank<=2 and share>=.80:
                tier=1 if r["official"] else 3
            elif rank<=2 and share>=.70 and (independent or pct>=.70):
                tier=4 if r["official"] else 5
            elif independent and pct>=.65 and share>=.45 and rank<=3:
                tier=6 if r["official"] else 7
            else:continue
            # Prefer independent agreement, confident leads, and many distinct players.
            # A qualified but less conventional third example is useful for human review.
            rivals=max(v for a,v in r["scores"].items() if a!=ax)
            gap=(r["scores"][ax]-rivals)/r["peak"]
            support=min(1,math.log1p(r["players"])/math.log(10001))
            col=index[r["family"]]
            for slot in range(3):
                confidence=2*specialist+1.3*mention+.8*mina+1.5*pct+2.4*share+support
                if slot==0:confidence+=1.7*gap
                if slot==1:confidence+=1.4*support
                if slot==2:confidence+=.75*(1-min(1,abs(gap)))
                score=1000-35*tier+confidence
                k=3*j+slot
                if score>merit[k,col]:
                    merit[k,col]=score
                    best[k,col]=(r,dict(axis=ax,model_first=first,axis_rank=rank,
                        relative=round(share,3),specialist=specialist,mentioned=mention,
                        mina4=mina,motion_percentile=round(pct*100,1)))
    merit[:,len(families):]=0
    chosen=[]
    for slot,col in zip(*linear_sum_assignment(merit,maximize=True)):
        if (slot,col) not in best:continue
        r,meta=best[slot,col]
        chosen.append({**{k:r[k] for k in ("md5","title","hard","official","stars","oj","players","winner","scores")},
                       "band":band,**meta})
    return chosen


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("entries",type=Path)
    ap.add_argument("--dest",type=Path,default=HERE/"candidates.json")
    args=ap.parse_args()
    grouped=pool(args.entries)
    records=[r for band in range(3,27) for r in choose(band,grouped[band])]
    for band in range(3,27):
        group=sorted((r for r in records if r["band"]==band),key=lambda r:hashlib.sha256(("review/1/"+r["md5"]).encode()).digest())
        for n,r in enumerate(group,1):r["id"]=f"{band:02d}-{n:02d}"
    args.dest.write_text(json.dumps(records,ensure_ascii=False,indent=1)+"\n")
    print(len(records),"distinct",len({r["md5"] for r in records}),"official",sum(r["official"] for r in records),"D first",sum(r["model_first"] for r in records))
    for band in range(3,27):
        count=[sum(r["band"]==band and r["axis"]==ax for r in records) for ax in AXES]
        if count!=[3]*5:print(band,count)


if __name__=="__main__":
    main()
