"""Replay original measurements and the independently preserved key order."""
import csv
import gzip
import subprocess
import sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
V53 = HERE.parent
sys.path.insert(0, str(V53 / "attribution"))
from data import Data, NAMES, PRIMARY, keyed
from fit import roles
from validate import evaluate
from audit import write


class Study(Data):
    def __init__(self):
        super().__init__()
        with gzip.open(V53/"attribution/results/charts-v53e.tsv.gz", "rt") as f:
            self.catalog = keyed(f.read().splitlines())
        self.e = np.array([self.catalog[k][:8] for k in self.keys], float)
        with gzip.open(V53/"risk/results/audit-6238.tsv.gz", "rt") as f:
            self.stats = list(csv.DictReader(f, delimiter="\t"))
        assert [r["md5"] for r in self.stats] == self.keys
        self.hard = np.array([float(r["walkure_hard"] or "nan") for r in self.stats])
        self.players = np.array([int(r["observed_players"]) for r in self.stats])
        self.ruler = np.array([float(r["typical_peak"] or "nan") for r in self.stats])
        self.high = np.isfinite(self.ruler) & (self.players >= 1000) & np.array(
            [r["trust_group"] not in {"top_oj5_proxy", "oj6_or_7"} for r in self.stats])
        assert self.high.sum() == 1090
        self.p, self.s, self.note = roles(self)
        self.tags = np.array([[a in tags for a in NAMES] for tags in self.c.labels])
        with (HERE/"examples.tsv").open() as f:
            examples = list(csv.DictReader(f, delimiter="\t"))
        self.examples = np.array([self.index[row["md5"]] for row in examples])
        assert not set(self.c.family[self.examples]) & set(self.c.family[self.reviewed])
        for i, row in zip(self.examples,examples):
            assert self.c.titles[i]==row["label"]
            self.p[i,NAMES.index(row["primary"])]=True
            if row["strong"]:
                self.s[i,NAMES.index(row["strong"])]=True
        self.other = ~np.isin(self.c.family, self.c.family[np.r_[self.reviewed,self.examples]])

    def replay(self, exe):
        from clock import align
        changes = {md:{} for md in self.events}
        with gzip.open(HERE/"key-clock.tsv.gz","rt") as f:
            for line in f:
                md,i,delta=line.split()
                assert abs(int(delta))==1
                changes[md][int(i)] = int(delta)
        lines = []
        for md, m in zip(self.keys, self.c.motion):
            seq = align(self.events[md],changes[md]) if md in self.events else ()
            row = [md, *m[21:93], len(seq), *(f"{us} {k}" for us, k in seq)]
            lines.append("\t".join(map(str, row)))
        result = subprocess.check_output([Path(exe).resolve()], input="\n".join(lines)+"\n", text=True)
        data = keyed(result.splitlines())
        assert list(data) == self.keys
        return np.asarray(list(data.values()), float).reshape(len(lines), 6, -1)


if __name__ == "__main__":
    d = Study()
    x = d.replay(sys.argv[1])
    np.save(sys.argv[2], x)
    print(x.shape)
    if len(sys.argv) > 3:
        rows = keyed(Path(sys.argv[3]).read_text().splitlines())
        diffs = np.array([x[d.index[k]]-np.array(rows[k], float).reshape(6, -1) for k in d.events])
        print(abs(diffs).max(axis=(0,2)))
