"""Use the same synthetic cases, original chart and restart checks as L.2."""
import argparse
import csv
import gzip
import hashlib
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

from cache_m import HERE, cache_table
sys.path.insert(0,str(HERE.parent/"field"))
from check_l import controls_f, phrases
from cohort_l import PRIMARY, NAMES


def acceleration(exe):
    patterns = {"NOTES":(7,16,104,2,21,32,74,1), "DELAY":(1,8,2,16,4,32,64),
                "JACK":(1,), "CHORD":(3,), "SCRATCH":(128,)}
    with tempfile.TemporaryDirectory() as td:
        cases=[]
        for name,masks in patterns.items():
            for gap in [12,8,6,4,3,2,1]:
                data=controls_f.bms([(100+j*gap,masks[j%len(masks)]) for j in range(480)])
                f=Path(td)/(hashlib.md5(data).hexdigest()+".bms")
                f.write_bytes(data)
                cases.append((name,120//gap,f))
        data=subprocess.check_output([exe.resolve(),*(f for _,_,f in cases)],text=True)
    last={}
    with (HERE/"results/acceleration.tsv").open("w") as f:
        print("axis","rows_per_second","score",sep="\t",file=f)
        for (name,rate,path),row in zip(cases,data.splitlines(),strict=True):
            md,*values=row.split()
            score=float(values[PRIMARY[NAMES.index(name)]])
            print(name,rate,score,sep="\t",file=f)
            assert path.stem==md and score>last.get(name,0), (name,rate,score,last)
            last[name]=score
    print(len(cases),"rate controls passed")


def catalog(exe, inputs, root=HERE, version="v53m", table=None, workers=1):
    from concurrent.futures import ThreadPoolExecutor
    table=table or cache_table()
    with gzip.open(root / f"results/charts-{version}.tsv.gz", "rt") as f:
        rows = [line.split() for line in f]
    assert len(rows) == 6238 and all(len(r) == 15 and r[-1] in {"summary", "timed"} for r in rows)
    timed = [r for r in rows if r[-1] == "timed"]
    charts = [inputs / (r[0]+".bms") for r in timed]
    assert len(timed) == 2755 and all(hashlib.md5(p.read_bytes()).hexdigest() == p.stem for p in charts)
    def check(mode):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            if mode != "cold":
                with (folder / f"charts-{version}.tsv").open("w") as f:
                    for r in timed:
                        # A stale placeholder must be replaced even on a warm restart.
                        row = r if mode == "timed" else [r[0], *(["0"]*8), *r[9:-1], "summary"]
                        f.write("\t".join(row) + "\n")
            out = folder / "game.tsv"
            subprocess.run([exe.resolve(), folder, out, *charts], check=True)
            lines = out.read_text().splitlines()
            assert len(lines) == len(timed)
            for line, r in zip(lines, timed):
                expected = [*r[:9], r[13], r[12]]
                assert line.split()[:11] == expected, (r[0], line, expected)
            with sqlite3.connect(folder / "local.db") as db:
                n, = db.execute(f"select count(*) from {table} where mode=7").fetchone()
                assert n == (0 if mode == "timed" else len(timed)), (mode, n)
            db.close()
            print(mode, len(lines), "charts and restart passed",flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(check,("cold","timed","summary")))


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--direct",type=Path)
    p.add_argument("--game",type=Path,nargs=2)
    p.add_argument("--workers",type=int,default=1)
    args=p.parse_args()
    if args.direct:
        controls_f.HERE=phrases.HERE=HERE
        controls_f.synthetic(args.direct)
        phrases.check(args.direct)
        acceleration(args.direct)
    if args.game:
        catalog(*args.game,workers=args.workers)
