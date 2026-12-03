"""Lightweight checks for resuming work without the 249 original BMS files."""
from pathlib import Path
import csv
import gzip
import hashlib
import json
import math

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"results"


def rows(path):
    with path.open(encoding="utf-8") as f:
        yield from csv.DictReader(f,delimiter="\t")


def unpack(path):
    data=gzip.decompress(path.read_bytes())
    records=[line.split("\t") for line in data.decode().splitlines()]
    assert len(records)==6238 and all(len(row)==15 for row in records)
    assert len({row[0] for row in records})==6238
    return hashlib.sha256(data).hexdigest(),records


def main():
    report=json.loads((OUT/"summary.json").read_text())
    old=ROOT.parent/"concurrent/results"
    previous,initial=unpack(old/"charts-v53i.tsv.gz")
    current,final=unpack(OUT/"charts-v53j.tsv.gz")
    assert previous==json.loads((old/"summary.json").read_text())["catalog_sha256"]
    assert current==report["catalog_sha256"]
    costs={row["md5"]:row for row in rows(OUT/"risk.tsv")}
    motion={row["md5"] for row in rows(OUT/"speed-tests.tsv")}
    assert len(costs)==39 and len(motion)==249
    assert motion=={row["md5"] for row in rows(OUT/"signals.tsv")}
    assert motion=={row["md5"] for row in rows(OUT/"scratch-pairs.tsv")}
    same=adjusted=0
    for a,b in zip(initial,final):
        md=b[0]
        assert a[0]==md and a[9:]==b[9:] and a[6]==b[6] and a[8]==b[8]
        assert all(math.isfinite(float(v)) and float(v)>=0. for v in b[1:9])
        assert b[-1]==("timed" if md in motion else "summary")
        if md in motion:
            continue
        if md in costs:
            adjusted+=1
            # The exported risk factor has only six decimals.
            for column in (1,2,3,4,5,7):
                assert abs(float(b[column])-float(a[column])*float(costs[md]["factor"]))<.006
        else:
            same+=1
            assert a==b
    assert (same,adjusted)==(5955,34)
    held=list(rows(OUT/"held-scale.tsv"))
    assert len(held)==177 and {r["md5"] for r in held}<=motion
    for model in ("I","J"):
        actual=sum(abs(float(r[model])-float(r["ruler"]))>100 for r in held)
        assert actual==report["timed_out_of_family"]["all"][model]["beyond100"]
    for name in ("I_group_cv","J_group_cv","I","J"):
        rated=[r for r in rows(OUT/"margins.tsv") if r["model"]==name]
        assert len(rated)==97 and len({r["md5"] for r in rated})==97
        assert sum(r["winner"] in r["primary"].split("+") for r in rated)==report[name]["winner"]
    print("Verified 6238 unique charts, 249 timed, 34 header only, 5955 untouched, 177 errors and 97 labels")


if __name__=="__main__":
    main()
