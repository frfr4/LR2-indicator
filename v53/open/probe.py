"""Reproduce the ten reports and test for compression in the M release."""
from collections import Counter
from pathlib import Path
import csv
import gzip
import hashlib
import sys

HERE=Path(__file__).resolve().parent
OUT=HERE/"results"
AXES=("NOTES","TECH","DELAY","JACK","CHORD","STAMINA","SCRATCH","SOF-LAN")


def read(path):
    with (gzip.open(path,"rt",encoding="utf8") if path.suffix==".gz" else path.open(encoding="utf8")) as f:
        return list(csv.DictReader(f,delimiter="\t"))


def table(path):
    with gzip.open(path,"rt") as f:
        rows=[line.split() for line in f]
    assert len(rows)==len({r[0] for r in rows})==6238
    return {r[0]:r for r in rows}


def before():
    return table(HERE.parent/"range/results/charts-v53m.tsv.gz")


def catalog():
    return read(HERE.parent/"risk/results/audit-6238.tsv.gz")


def targets():
    v=before()
    return {r["md5"] for r in catalog() if v[r["md5"]][-1]=="summary" and
            (1<=float(r["walkure_hard"] or 0)<3 or float(v[r["md5"]][8])>=100)}


if __name__=="__main__":
    v=before()
    s=read(HERE/"screens.tsv")
    stages=read(OUT/"baseline.tsv")
    assert len(stages)==60 and len(s)==10
    direct={}
    if len(sys.argv)>1:
        with Path(sys.argv[1]).open() as f:
            direct={r[0]:r[1:9] for r in map(str.split,f)}
    for row in s:
        md=row["md5"]
        assert v[md][-1]=="timed" and v[md][12]==row["HARD"]
        assert [row[a] for a in AXES]==v[md][1:9]
        if direct:
            assert [round(float(k),2) for k in direct[md]]==list(map(float,v[md][1:9]))
    assert len({(r["md5"],r["axis"]) for r in stages})==60
    assert {r["md5"] for r in s}=={r["md5"] for r in stages}
    assert [sum(float(r[8])>=k for r in v.values()) for k in [600,800,1000]]==[8,0,0]
    assert len(targets())==80
    print("Ten M panels, 80 ratings, 60 traces, 6,238 rows, 80 additional timing candidates")
