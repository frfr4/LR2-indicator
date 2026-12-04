"""공개 BMS 난이도표와 원본 S 네이티브 출력에서 TECH 고득점·최고축을 집계한다."""
import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path


AXES = ("notes","tech","delay","jack","chord","stamina","scratch","soflan")
TABLES = ("satellite","stella","insane","overjoy")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(native):
    items = {}
    with native.open(encoding="utf8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            key = row["md5"]
            if key in items:
                raise ValueError("중복 MD5")
            values = {k:int(round(100*float(row["axis_"+k]))) for k in AXES}
            if any(abs(v/100-float(row["axis_"+k]))>1e-8 for k,v in values.items()):
                raise ValueError("네이티브 표시 정밀도 불일치")
            items[key] = values
    return items


def names(directory):
    out = {}
    for name in TABLES:
        rows = json.loads((directory/(name+".json")).read_text(encoding="utf-8-sig"))
        out[name] = {r["md5"].lower():str(r["title"]) for r in rows}
    return out


def quantile(ordered, q):
    position = (len(ordered)-1)*q
    lo = math.floor(position)
    hi = math.ceil(position)
    return round((ordered[lo]*(hi-position)+ordered[hi]*(position-lo))/100 if lo!=hi else ordered[lo]/100, 4)


def measure(items, group, catalog):
    if set(group)-set(items):
        raise ValueError("표에 원본 S 미측정 항목이 있습니다")
    ordered = sorted(group,key=lambda k:(-items[k]["tech"],k))
    def leaders(key):
        s=items[key]
        return [a for a in AXES if s[a]==max(s.values())]
    def example(key):
        return dict(md5=key,title=catalog.get(key),tech=items[key]["tech"]/100,
                    highest=leaders(key),highest_score=max(items[key].values())/100)
    values=sorted(items[k]["tech"] for k in ordered)
    tech_leads=[key for key in ordered if "tech" in leaders(key)]
    thresholds={}
    for level in (1000,1500):
        ge=[k for k in ordered if items[k]["tech"]>=100*level]
        gt=[k for k in ge if items[k]["tech"]>100*level]
        counts=Counter("+".join(leaders(k)) for k in gt)
        thresholds[str(level)]=dict(at_or_above=len(ge),strictly_above=len(gt),
            another_axis_strictly_higher=sum("tech" not in leaders(k) for k in gt),
            highest_combinations_above=dict(counts))
    return dict(charts=len(group), percentiles={str(q):quantile(values,q) for q in (.5,.9,.99,.999)},
                top_tech=[example(k) for k in ordered[:3]],
                tech_highest_including_ties=len(tech_leads),
                highest_tech_when_it_leads=example(tech_leads[0]) if tech_leads else None,
                thresholds=thresholds)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("native",type=Path)
    p.add_argument("tables",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    items=load(a.native)
    tables=names(a.tables)
    title={k:v for table in tables.values() for k,v in table.items()}
    groups={"all_native":set(items),"insane_or_overjoy":set(tables["insane"])|set(tables["overjoy"]),
            "insane":set(tables["insane"]),"overjoy":set(tables["overjoy"])}
    result=dict(native_sha256=sha(a.native),table_sha256={n:sha(a.tables/(n+".json")) for n in TABLES},
                groups={n:measure(items,g,title) for n,g in groups.items()})
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
