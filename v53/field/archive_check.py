"""Offline archive checks for all three versions. Uses only the Python standard library."""
from collections import Counter
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path

HERE=Path(__file__).resolve().parent
AXES=["NOTES","TECH","DELAY","JACK","CHORD","SCRATCH"]


def records(path):
    with (gzip.open(path,"rt") if path.suffix==".gz" else path.open()) as f:
        return list(csv.DictReader(f,delimiter="\t"))


def table(folder,tag):
    blob=gzip.decompress((folder/f"charts-{tag}.tsv.gz").read_bytes())
    check=json.loads((folder/"summary.json").read_text())
    assert hashlib.sha256(blob).hexdigest()==check["catalog_sha256"]
    lines=[row.split("\t") for row in blob.decode().splitlines()]
    assert len(lines)==6238
    assert all(len(r)==15 and r[-1] in {"timed","summary"} and
               all(math.isfinite(float(v)) and float(v)>=0 for v in r[1:9]) for r in lines)
    pairs={r[0]:r[1:] for r in lines}
    assert len(pairs)==len(lines)
    return pairs


def winner(v):
    values=[float(v[i]) for i in (0,1,2,3,4,6)]
    return AXES[values.index(max(values))]


def main():
    before=table(HERE.parent/"articulation/results","v53k")
    old={md for md,r in before.items() if r[-1]=="timed"}
    fresh=set()
    for f in (HERE/"events").glob("*.tsv.gz"):
        with gzip.open(f,"rt") as src:
            for row in src:
                md,*events=row.rstrip().split("\t")
                assert md not in old|fresh and md in before and events
                fresh.add(md)
                for event in events:
                    delta,bits,residual=map(int,event.split())
                    assert delta>=0 and 0<bits<256 and abs(residual)<=1
                    assert bits&127 or not residual
    assert (len(old),len(fresh))==(1188,1439)
    timed=old|fresh
    fields=records(HERE/"results/field.tsv")
    solo=[r for r in fields if r["category"]=="single"]
    assert (len(fields),len(solo),len({r["family"] for r in solo}))==(485,363,244)
    assert all(r["md5"] in fresh for r in fields)
    assert Counter(r["delta"] for r in solo)=={"-1":6,"0":340,"1":17}
    assert sum(r["table"]==r["K"] for r in solo)==285
    assert sum(r["table"]==r["L"] for r in solo)==296
    assert len(records(HERE/"results/motions.tsv.gz"))==len(timed)
    assert len(records(HERE/"results/speed.tsv.gz"))==len(timed)
    reference=None
    for root,tag in [(HERE,"v53l"),(HERE/"ruler","v53l1"),(HERE/"upper","v53l2")]:
        folder=root/"results"
        current=table(folder,tag)
        assert list(current)==list(before)
        assert timed=={md for md,r in current.items() if r[-1]=="timed"}
        for md,r in current.items():
            base=before[md]
            assert r[8:-1]==base[8:-1] and (r[5],r[7])==(base[5],base[7])
            if md not in timed:
                assert r==base
            if reference:
                assert winner(r)==winner(reference[md])
        reference=current
        assert all(winner(current[r["md5"]])==r["L"] for r in fields)
        cases=records(folder/"judgments.tsv")
        sure=[r for r in cases if r["primary"]]
        assert len(cases)==101 and len(sure)==97
        assert all(winner(current[r["md5"]]) in r["primary"].split("+") for r in sure)
        assert len(records(folder/"scratch-pairs.tsv"))==len(timed)
        assert len(records(folder/"phrases.tsv"))==90
        if tag!="v53l":
            misses=records(folder/"disagreements.tsv")
            assert len(misses)==67 and sum(int(r["new_loss"]) for r in misses)==6
            assert all(int(r["expected_rank"])==2 for r in misses if r["new_loss"]=="1")
            bands=records(folder/"bands.tsv")
            assert sum(int(r["charts"]) for r in bands if r["players"]=="all" and r["version"]=="K")==1213
        print(tag,len(current),"rows",len(timed),"timed",len(sure),"confirmed",len(solo),"single-table")
    print("archive OK")


if __name__=="__main__":
    main()
