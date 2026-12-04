"""동결된 공개 해설·전문표에서 허용한 MD5에 대해서만 근거를 추출한다."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
import os
from pathlib import Path
import sys

from annotations import classify

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"data"))
from split import read,write,sha
sys.path.insert(0,str(HERE.parents[1]/"matched"))
from collect import boundary

FIELDS=("md5","family","kind","source","evidence","hits","field","scope","text")
VERIFIED={"getaji":"2ed8213f5fc6bf5b719057182ce087efd24460d6fd21b5565510c21d99d8f559",
          "mochi":"96f10e88789a674aebfd9b5dd214869b8949c784bea4a6e1ad9cf49fae3b99fb",
          "normal2":"c22fda6e634256b5e734d4be07df1683219f485e58d1c724995187718faeebef",
          "khibine":"a4ca06e833a25bab51fe5d13922dfe3ed50aab7570adc2410b3d772cdf797886",
          "gachi":"8c0b086c855af0bf36586ffeef4b6ff8658023f8220a8d67de394830c80a1e41",
          "minijack":"92ccb69376f79442ac987610394d4ee76e7acb92acec85c6de714d9e38e7f60f",
          "vertical":"b177414b0c71dd6c9e0300c847cb2b2d8d0ad3d682d9385e9ae1d480e66c8209"}


def groups(data):
    train,info=boundary(data)
    walk=read(data/"external/old-crosswalk.tsv")
    external=read(data/"external/charts.tsv")
    eroots={r["family"] for r in external}
    roles=defaultdict(set)
    for r in walk:roles[r["family"]].add(r["old_role"])
    out=defaultdict(dict)
    for r in walk:
        m,f,old=r["md5"],r["family"],r["old_role"]
        key=old
        if old in ("train","select") and (f in eroots or roles[f]!={old}):key="cross_role_quarantine"
        out[key][m]=f
    for r in external:out["new_"+r["role"]][r["md5"]]=r["family"]
    assert set(out["train"])==train.keys() and len(train)==2067
    assert sum(map(len,out.values()))==6420+768
    return out


def extract(private,out,ids):
    base=private/"radarlearn-20261204/data";snap=out/"snapshots"
    paths={"getaji":private/"coverage/getaji.json","mochi":private/"coverage/mochi.json",
           **{s:base/"sources"/(s+".json") for s in ("normal2","khibine","gachi")},
           **{s:snap/(s+".json") for s in ("minijack","vertical")}}
    rows=set()
    for source,p in paths.items():
        if sha(p)!=VERIFIED[source]:raise ValueError(f"공식 원문 체크섬이 다릅니다 {source}")
        for r in json.loads(p.read_bytes().decode("utf-8-sig")):
            m=(r.get("md5") or "").lower()
            if m not in ids:continue
            family=ids[m]
            if source in ("minijack","vertical","gachi"):
                reg={"minijack":"mixed_rehit_table","vertical":"vertical_table_unsized","gachi":"jack_or_chord_table"}[source]
                rows.add((m,family,reg,source,"registration","","table","unspecified",""))
            for field in ("tag","comment") if source=="normal2" else ("comment",):
                for kind,count,quote,scope in classify(r.get(field)):
                    strength="mention" if kind in ("short_explicit","counted_four_plus","long_explicit","anchor_rehit_explicit","alternating_short_explicit") else "context"
                    rows.add((m,family,kind,source,strength,count,field,scope,quote))
    return [dict(zip(FIELDS,row)) for row in sorted(rows)]


def summaries(rows,ids):
    kinds=sorted({r["kind"] for r in rows})
    return dict(charts=len(ids),families=len(set(ids.values())),with_signal=len({r["md5"] for r in rows}),
                unmarked=len(set(ids)-{r["md5"] for r in rows}),rows=len(rows),
                distinct_charts_by_kind={k:len({r["md5"] for r in rows if r["kind"]==k}) for k in kinds},
                distinct_families_by_kind={k:len({r["family"] for r in rows if r["kind"]==k}) for k in kinds},
                exact_hits_charts={k:len({r["md5"] for r in rows if r["hits"]==k}) for k in sorted({r["hits"] for r in rows}-{""})})


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("private",type=Path)
    ap.add_argument("phase",choices=("train","sealed"))
    a=ap.parse_args();p=a.private.resolve();t=p/"radarlearn-20261204";out=t/"jackruns/sources"
    roles=groups(t/"data")
    for name,idx in sorted(roles.items()):
        if (a.phase=="train")!=(name=="train"):continue
        dest=out if name=="train" else out/"sealed-v3"
        rows=extract(p,out,idx)
        write(dest/(name+".tsv"),FIELDS,rows)
        report=summaries(rows,idx)
        report["source_sha256"]=VERIFIED
        report["labels_sha256"]=sha(dest/(name+".tsv"))
        (dest/(name+".json")).write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
        if name=="train":print(json.dumps(report))


if __name__=="__main__":
    os.umask(0o077)
    main()
