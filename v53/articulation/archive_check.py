"""Self-contained validation of the preserved K catalog and measurements."""
from pathlib import Path
import csv
import gzip
import hashlib
import json
import math
import statistics

HERE=Path(__file__).resolve().parent
OUT=HERE/"results"
OLD=HERE.parent/"transfer/results"
NAMES=("NOTES","TECH","DELAY","JACK","CHORD","SCRATCH")


def read(path):
    with (gzip.open(path,"rt") if path.suffix==".gz" else path.open()) as src:
        return list(csv.DictReader(src,delimiter="\t"))


def table(path,summary):
    data=gzip.decompress(path.read_bytes())
    assert hashlib.sha256(data).hexdigest()==summary["catalog_sha256"]
    rows=[r.split("\t") for r in data.decode().splitlines()]
    assert len(rows)==6238 and len({r[0] for r in rows})==6238
    assert all(len(r)==15 and all(math.isfinite(float(x)) and float(x)>=0. for x in r[1:9]) for r in rows)
    return rows


def main():
    report=json.loads((OUT/"summary.json").read_text())
    old=table(OLD/"charts-v53j.tsv.gz",json.loads((OLD/"summary.json").read_text()))
    new=table(OUT/"charts-v53k.tsv.gz",report)
    initial={row[0] for row in old if row[-1]=="timed"}
    extra=set()
    for path in (HERE/"events").glob("*.tsv.gz"):
        with gzip.open(path,"rt") as stream:
            for line in stream:
                md,events=line.split("\t",1)
                assert md not in initial|extra and events.strip()
                extra.add(md)
    assert (len(initial),len(extra))==(249,939)
    timed=initial|extra
    for a,b in zip(old,new):
        assert a[0]==b[0] and a[9:14]==b[9:14] and a[6]==b[6] and a[8]==b[8]
        if b[0] in timed:
            assert b[-1]=="timed"
        else:
            assert a==b and b[-1]=="summary"
    by_id={row[0]:row for row in new}
    for name in ("signals.tsv.gz","scratch-pairs.tsv","speed.tsv.gz"):
        data=read(OUT/name)
        assert len(data)==len(timed) and {v["md5"] for v in data}==timed
        for row in data:
            if name=="scratch-pairs.tsv":
                assert all(float(row[n])==0. for n in NAMES[:5])
                continue
            cells=by_id[row["md5"]]
            prefix="K_" if name=="signals.tsv.gz" else "base_"
            assert all(float(row[prefix+n])==float(cells[j]) for n,j in zip(NAMES,(1,2,3,4,5,7)))
            if name=="speed.tsv.gz":
                assert max(float(row["fast_"+n]) for n in NAMES)>=max(float(row["slow_"+n]) for n in NAMES)
    labels=[r for r in read(OUT/"judgments.tsv") if r["primary"]]
    assert len(labels)==97
    for method in ("J","J_cv","K","K_cv"):
        result=report["roles"][method]
        winner=exact=joint=0
        for row in labels:
            z=[float(row[method+"_"+a]) for a in NAMES]
            first=NAMES[z.index(max(z))]
            relevant={a for a,v in zip(NAMES,z) if v>=.8*max(z)}
            expected=set(row["primary"].split("+"))
            assert first==row[method] and relevant==set(row[method+"_strong"].split("+"))
            winner+=first in expected
            exact+=relevant==expected
            joint+=len(expected)>1 and relevant>=expected
        assert (winner,exact,joint)==(result["winner"],result["exact_all"],result["covered"])
    high=read(OUT/"high-support.tsv")
    assert len(high)==1090 and len({r["md5"] for r in high})==1090
    assert all(r["md5"] in timed and int(r["players"])>=1000 for r in high)
    assert sum(int(r["K_fit"]) for r in high)==468
    assert all(not int(r["K_fit"]) or not any(int(r[col]) for col in ("gap","original","separate_reserved")) for r in high)
    selected=[r for r in high if int(r["separate_reserved"])]
    assert all(not int(r["old_scale_fit"]) and r["split"]=="reserved" for r in selected)
    held=read(OUT/"held-errors.tsv")
    for rows,meta in ((high,report["native"]["all"]),(selected,report["native"]["separate_reserved"]),
                      (held,report["folds"]["original"])):
        for key in ("J","K"):
            err=[abs(float(r[key])-float(r["target"])) for r in rows]
            assert len(err)==meta[key]["n"] and sum(n>100 for n in err)==meta[key]["beyond100"]
            assert abs(statistics.median(err)-meta[key]["median"])<=.00501
    assert len(held)==177
    upper=[r for r in read(OUT/"upper26.tsv") if int(r["players"])>=1000]
    assert len(upper)==11 and all(r["md5"] in timed for r in upper)
    pairs=read(OUT/"motor-pairs.tsv")
    assert len(pairs)==15 and all(float(r["first_score"])>float(r["other_score"]) for r in pairs)
    print("Verified 6238 unique charts, 1188 timelines, 5050 untouched summaries, 1090 + 11 high-support charts, 177 held and 97 primary judgments")


if __name__=="__main__":
    main()
