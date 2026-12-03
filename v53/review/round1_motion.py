"""Recheck timed key contacts for the first ballot using native 7-key input."""
import argparse
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

from check_round1 import HERE, ballot

sys.path.insert(0, str(HERE.parent / "compound"))
from audit import write
from event_timing import read_charts


EXTRA = HERE / "round1-events.tsv.gz"
BASE = HERE.parent / "compound/results/key-events.tsv.gz"


def extract(folder, decoder, missing):
    paths = [folder / (md + ".bms") for md in sorted(missing)]
    for path in paths:
        if hashlib.md5(path.read_bytes()).hexdigest() != path.stem:
            raise ValueError("Wrong original " + path.name)
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        table = Path(tmp) / "events.tsv"
        with table.open("wb") as out:
            subprocess.run([decoder.resolve(), *paths], check=True, stdout=out)
        events = dict(read_charts(table))
    if set(events) != missing:
        raise ValueError("Incomplete 7-key extraction")
    write(EXTRA, ["md5", "time_us", "key_mask", "scratch_heads"],
          ([md, *event] for md in sorted(events) for event in events[md]))


def describe(events):
    keys = [(t, mask) for t, mask, _ in events if mask]
    pairs = [(a, b) for (_, a), (_, b) in zip(keys, keys[1:])]
    # A repeated lane can coexist with changing accompaniment. Follow that same
    # lane in every consecutive keyboard row, even if the chord width changes.
    longest = 0
    for lane in range(7):
        start = 0
        for i, (t, mask) in enumerate(keys):
            if not mask & (1 << lane):
                start = i + 1
            elif i - start + 1 > longest:
                longest = i - start + 1
                lane_run = [lane + 1, longest, keys[start][0], t]
    # The next row after any overlap starts a new run of disjoint key sets.
    boundaries = [0] + [i + 1 for i, (a, b) in enumerate(pairs) if a & b] + [len(keys)]
    left, right = max(zip(boundaries, boundaries[1:]), key=lambda p: p[1] - p[0])
    disjoint = keys[left:right]
    chord_pairs = [(a, b) for a, b in pairs if min(a.bit_count(), b.bit_count()) >= 2]
    return [
        len(keys), sum(k.bit_count() > 1 for _, k in keys),
        sum(s for _, _, s in events), sum(s for _, k, s in events if k),
        sum(bool(a & b) for a, b in pairs), sum(bool(a & b) for a, b in chord_pairs),
        sum(not a & b for a, b in chord_pairs), *lane_run, len(disjoint),
        sum(k.bit_count() > 1 for _, k in disjoint), disjoint[0][0], disjoint[-1][0]
    ]


def run(folder, decoder):
    ids = {chart["md5"]: chart["id"] for chart, *_ in ballot()}
    charts = {md: events for md, events in read_charts(BASE) if md in ids}
    missing = ids.keys() - charts.keys()
    if folder:
        extract(folder, decoder, missing)
    extra = dict(read_charts(EXTRA))
    if set(extra) != missing:
        raise ValueError("Review events differ from the roster")
    charts.update(extra)
    header = ["id", "md5", "key_rows", "multi_rows", "scratch", "scratch_with_keys",
              "shared_pairs", "shared_chord_pairs", "disjoint_chord_pairs",
              "lane", "consecutive_rows", "lane_start_us", "lane_end_us",
              "disjoint_rows", "disjoint_multi_rows", "disjoint_start_us", "disjoint_end_us"]
    write(HERE / "round1-motion.tsv", header,
          ([code, md, *describe(charts[md])] for md, code in ids.items()))
    print(len(charts), "charts,", len(extra), "additional,", sum(map(len, charts.values())), "events")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--originals", type=Path)
    parser.add_argument("--decoder", type=Path)
    args = parser.parse_args()
    if bool(args.originals) != bool(args.decoder):
        parser.error("Supply both --originals and --decoder to rebuild archived timings.")
    run(args.originals, args.decoder)
