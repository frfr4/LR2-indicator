"""Regression cases for movement, interrupted jacks and the game catalog."""
import argparse
import csv
import gzip
import hashlib
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "etterna"))
from check_controls import bms, run


def synthetic(exe):
    out = HERE / "results/controls.tsv"
    run(exe, out)
    with out.open() as f:
        reader = csv.DictReader(f, delimiter="\t")
        axes = reader.fieldnames[2:]
        scores = {r["case"]: {axis: float(r[axis]) for axis in axes} for r in reader}
    pair = scores["handstream_plus_jack_later"]
    assert min(pair["NOTES"], pair["JACK"]) >= .8*max(pair.values())

    def pattern(masks, gaps):
        tick, events = 20, []
        for i in range(257):
            events.append((tick, masks[i % len(masks)]))
            tick += gaps[i % len(gaps)]
        return bms(events)

    cases = {"moving_anchor": pattern((11, 5), (12,)), "rotating_grip": pattern((3, 5, 6), (12,)),
             "regular_grip": pattern((3, 3, 5, 5), (18,)), "uneven_grip": pattern((3, 3, 5, 5), (12, 24))}
    with tempfile.TemporaryDirectory() as tmp, out.open("a") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        for name, content in cases.items():
            md = hashlib.md5(content).hexdigest()
            path = Path(tmp) / (md + ".bms")
            path.write_bytes(content)
            key, *row = subprocess.check_output([exe.resolve(), path], text=True).split()
            assert key == md and len(row) == len(axes)
            writer.writerow([name, md, *row])
            scores[name] = dict(zip(axes, map(float, row)))
    assert scores["moving_anchor"]["JACK"] > scores["moving_anchor"]["CHORD"]
    assert scores["rotating_grip"]["JACK"] < scores["rotating_grip"]["CHORD"]
    assert scores["uneven_grip"]["TECH"] > scores["regular_grip"]["TECH"]
    for axis in ("NOTES","TECH","DELAY","JACK","CHORD"):
        assert scores["jumpstream"][axis] == scores["jumpstream_plus_deck"][axis], axis
        assert pair[axis] >= scores["handstream"][axis], axis
    print(len(scores), "synthetic charts passed")


def catalog(exe, inputs):
    with gzip.open(HERE / "results/charts-v53f.tsv.gz", "rt") as f:
        rows = [line.split() for line in f]
    assert len(rows) == 6238 and all(len(r) == 15 and r[-1] in {"summary", "timed"} for r in rows)
    timed = [r for r in rows if r[-1] == "timed"]
    charts = [inputs / (r[0]+".bms") for r in timed]
    assert len(timed) == 249 and all(hashlib.md5(p.read_bytes()).hexdigest() == p.stem for p in charts)
    for mode in ("cold", "timed", "summary"):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            if mode != "cold":
                with (folder / "charts-v53f.tsv").open("w") as f:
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
                n, = db.execute("select count(*) from radar_v53f_chart where mode=7").fetchone()
                assert n == (0 if mode == "timed" else len(timed)), (mode, n)
            db.close()
            print(mode, len(lines), "charts and restart passed")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("exe", type=Path)
    p.add_argument("--game", nargs=2, type=Path, metavar=("REPLAY_ONE", "BMS_DIRECTORY"))
    args = p.parse_args()
    synthetic(args.exe)
    if args.game:
        catalog(*args.game)
