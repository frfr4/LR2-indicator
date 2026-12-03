"""Replay measurements from the preserved cohort, attaching event order only where available."""
import csv
import gzip
import json
import subprocess
import sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
V53 = HERE.parent
sys.path[:0] = [str(V53 / "research"), str(V53 / "compound"), str(V53 / "review")]
from cohort import AXES, PRIMARY, Cohort, keyed
from event_timing import read_charts
from check_round1 import ballot

NAMES = [AXES[i] for i in PRIMARY]


class Data:
    def __init__(self):
        self.c = Cohort()
        self.keys = self.c.keys
        self.index = {k: i for i, k in enumerate(self.keys)}
        with gzip.open(V53 / "etterna/results/charts.tsv.gz", "rt") as f:
            self.rows = list(csv.DictReader(f, delimiter="\t"))
        assert self.keys == [row["md5"] for row in self.rows]
        self.d = np.array([[float(row[a]) for a in AXES] for row in self.rows])
        self.events = {}
        for path in ("compound/results/key-events.tsv.gz", "etterna/results/example-events.tsv.gz",
                     "review/round1-events.tsv.gz"):
            for md, events in read_charts(V53 / path):
                if md in self.events or md not in self.index:
                    raise ValueError("unexpected timeline " + md)
                self.events[md] = events
        self.timed = np.array([md in self.events for md in self.keys])
        self.votes = {self.index[r["md5"]]: (r["id"], p, s, m) for r, p, s, m in ballot()}
        self.reviewed = np.array(list(self.votes))
        assert self.timed[self.reviewed].all()

    def replay(self, exe):
        lines = []
        for md, d, m in zip(self.keys, self.d, self.c.motion):
            events = self.events.get(md, ())
            line = "\t".join(map(str, [md, *d, *m, len(events)]))
            if events:
                line += "\t" + "\t".join(f"{t} {k}" for t, k, _ in events)
            lines.append(line)
        text = subprocess.check_output([str(Path(exe).resolve())], input="\n".join(lines)+"\n", text=True)
        table = keyed(text.splitlines())
        assert list(table) == self.keys
        return np.array(list(table.values()), dtype=float)


if __name__ == "__main__":
    data = Data()
    features = data.replay(sys.argv[1])
    print(features.shape, data.timed.sum())
    np.save(sys.argv[2], features)
