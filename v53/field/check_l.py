"""Run the same pattern controls and replay the L game cache."""
import argparse
from pathlib import Path
import gzip
import hashlib
import sqlite3
import subprocess
import tempfile

from cache_l import cache_table
from cohort_l import HERE, timed as timed_rows

from inputs import Study, keyed, write, NAMES
import numpy as np
import controls_f
import phrases


def ablation(path,root=HERE):
    d=Study()
    table=keyed(path.read_text().splitlines())
    assert set(table)==set(np.array(d.keys)[timed_rows(d)])
    rows=[]
    for md in sorted(table):
        original,bare=np.array(table[md],float).reshape(2,8)
        np.testing.assert_array_equal(original[:5],bare[:5],err_msg=md)
        assert bare[6]==0
        rows.append([md,d.c.titles[d.index[md]],original[6],*(original[:5]-bare[:5])])
    write(root/"results/scratch-pairs.tsv",["md5","title","SCRATCH",*NAMES[:5]],rows)
    print(len(rows),"unchanged keyboard comparisons")


def catalog(exe, inputs, root=HERE, version="v53l", table=None, workers=1):
    from concurrent.futures import ThreadPoolExecutor
    table=table or cache_table()
    with gzip.open(root / f"results/charts-{version}.tsv.gz", "rt") as f:
        rows = [line.split() for line in f]
    assert len(rows) == 6238 and all(len(r) == 15 and r[-1] in {"summary", "timed"} for r in rows)
    timed = [r for r in rows if r[-1] == "timed"]
    charts = [inputs / (r[0]+".bms") for r in timed]
    assert len(timed) == 2627 and all(hashlib.md5(p.read_bytes()).hexdigest() == p.stem for p in charts)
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
    p.add_argument("direct",type=Path)
    p.add_argument("--pairs",type=Path)
    p.add_argument("--game",nargs=2,type=Path)
    args=p.parse_args()
    # Reuse the frozen test cases with output paths confined to L.
    controls_f.HERE=phrases.HERE=HERE
    controls_f.synthetic(args.direct)
    phrases.check(args.direct)
    if args.pairs:
        ablation(args.pairs)
    if args.game:
        catalog(*args.game)
