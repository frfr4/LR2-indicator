"""Check the upper range artifacts without any BMS files or external packages."""
import csv
import gzip
import json
import math
from pathlib import Path
import runpy

from cache_m import HERE, cache_table
helpers=runpy.run_path(str(HERE.parent/"field/archive_check.py"))
table,records,AXES=(helpers[k] for k in ("table","records","AXES"))

OUT=HERE/"results"


def main():
    old=table(HERE.parent/"field/upper/results","v53l2")
    new=table(OUT,"v53m")
    summary=json.loads((OUT/"summary.json").read_text())
    assert summary["cache"]==cache_table() and list(old)==list(new)
    fresh=set()
    for file in sorted((HERE/"events").glob("upper-*.tsv.gz")):
        with gzip.open(file,"rt") as f:
            for line in f:
                md,*events=line.strip().split("\t")
                assert md not in fresh and old[md][-1]=="summary" and events
                fresh.add(md)
                for event in events:
                    delta,bits,residual=map(int,event.split())
                    assert delta>=0 and 0<bits<256 and abs(residual)<=1
                    assert bits&127 or not residual
    assert len(fresh)==summary["new"]==128
    assert sum(r[-1]=="timed" for r in new.values())==summary["timed"]==2755
    def axes(row):
        return tuple(float(row[i]) for i in (0,1,2,3,4,6))
    def report(r,tag):
        return tuple(float(r[tag+"_"+a]) for a in AXES)
    changed={r["md5"]:r for r in records(OUT/"changes.tsv")}
    assert len(changed)==summary["changed"]==197
    flips=0
    for md,v in new.items():
        prior=old[md]
        assert v[8:-1]==prior[8:-1] and (v[5],v[7])==(prior[5],prior[7])
        if md in fresh:
            assert v[-1]=="timed"
        else:
            assert v[-1]==prior[-1]
            assert (prior!=v)==(md in changed)
        if md in changed:
            r=changed[md]
            before,after=report(r,"L2"),report(r,"M")
            if md not in fresh:
                assert before==axes(prior)
            assert after==axes(v) and before!=after and all(a<=b for a,b in zip(before,after))
            flips+=before.index(max(before))!=after.index(max(after))
    assert flips==summary["changed_winner"]==43
    screenshots=records(HERE/"screens.tsv")
    cases=records(OUT/"screens.tsv")
    assert len(cases)==len(screenshots)==len({r["md5"] for r in cases})==9
    for r,src in zip(cases,screenshots):
        md=src["md5"]
        assert md==r["md5"] and report(r,"L2")==tuple(float(src[a]) for a in AXES)
        assert report(r,"M")==axes(new[md]) and new[md][-1]=="timed"
        assert all(float(new[md][i])==float(src[a]) for i,a in [(5,"STAMINA"),(7,"SOF-LAN"),(11,"HARD")])
    bands=records(OUT/"bands.tsv")
    assert len(bands)==96 and {int(r["HARD"]) for r in bands}==set(range(3,27))
    last={}
    rates=records(OUT/"acceleration.tsv")
    assert len(rates)==35
    for r in rates:
        val=float(r["score"])
        assert math.isfinite(val) and val>last.get(r["axis"],0.)
        last[r["axis"]]=val
    print("6238 identities and metadata, 2755 timed, 128 extra clocks, 9 reports, 24 bands, 35 rate controls passed")


if __name__=="__main__":
    main()
