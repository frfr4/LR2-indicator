"""Rebuild the pattern candidate using the C++ scorer; emit diagnostics by MD5."""
import argparse
import csv
import hashlib
import json
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np
from cohort import AXES, PRIMARY, Cohort, keyed, lines

HERE = Path(__file__).resolve().parent


def table(c, directory):
    exe = directory / "replay53"
    subprocess.run(["c++", "-std=c++17", "-O2", str(HERE / "replay_table.cpp"), "-o", str(exe)], check=True)
    with tempfile.TemporaryFile(mode="w+") as joined:
        for k, row, motion in zip(c.keys, c.base, c.motion):
            joined.write(k + "\t" + "\t".join(map(str, [*row[:8], *motion])) + "\n")
        joined.seek(0)
        proc = subprocess.run([str(exe)], stdin=joined, capture_output=True, check=True, text=True)
    rows = keyed(proc.stdout.splitlines())
    assert list(rows) == c.keys
    return np.array([rows[k] for k in c.keys], dtype=float)


def histogram(v):
    return {str(k): int(n) for k, n in sorted(Counter(v).items())}


def rankings(score):
    s = score[:, PRIMARY]
    return 1 + (s[:, :, None] > s[:, None, :]).sum(axis=1)


def metrics(c, score, mask):
    s = score[mask][:, PRIMARY]
    ranks = rankings(score)[mask]
    labels = [v for v, take in zip(c.labels, mask) if take]
    positive = np.array([[AXES[a] in row for a in PRIMARY] for row in labels])
    specialist = {}
    for j, a in enumerate(PRIMARY):
        if AXES[a] == "TECH":
            continue
        r = ranks[positive[:,j],j]
        specialist[AXES[a]] = [len(r), int(sum(r == 1)), int(sum(r <= 2))]
    maximum = s.max(axis=1, keepdims=True)
    mixed = ((s >= .80*maximum) & (s > 0)).sum(axis=1)
    multi = positive.sum(axis=1) >= 2
    return dict(n=int(mask.sum()), specialist=specialist,
                winners=histogram(np.array(AXES)[np.array(PRIMARY)[s.argmax(1)]]),
                zeros=dict(zip((AXES[a] for a in PRIMARY), (s == 0).sum(0).tolist())),
                axes_within_80_percent_of_primary_peak=histogram(mixed),
                multi_label_n=int(multi.sum()),
                multi_label_all_top2=int(np.all(~positive[multi] | (ranks[multi] <= 2), axis=1).sum()))


def evaluate(c, score, out):
    base = c.base[:,:8]
    assert np.isfinite(score).all() and score.shape == base.shape and np.min(score) >= 0.
    for which in (PRIMARY, range(8)):
        assert np.array_equal(base[:,which].max(1), score[:,which].max(1))
    assert np.array_equal(score[:,[5,7]], base[:,[5,7]])
    assert np.array_equal(score == 0, base == 0)
    report = {}
    for name in ("all", "development", "reserved", "holdout"):
        mask = np.ones(len(score), bool) if name == "all" else c.split == name
        report[name] = {tag: metrics(c, values, mask) for tag, values in (("v52", base), ("candidate", score))}
    keys = [i for i, label in enumerate(c.labels) if label == {"JACK"}]
    for name, values in (("v52", base), ("candidate", score)):
        ix = np.array(PRIMARY)[values[keys][:,PRIMARY].argmax(1)]
        report.setdefault("jack_only_registration", {})[name] = histogram(np.array(AXES)[ix])
    with (out/"charts.tsv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["md5","family","split","title","weak_positive", *["v52_"+x for x in AXES], *AXES])
        for k, fam, split, title, labels, old, new in zip(c.keys,c.family,c.split,c.titles,c.labels,base,score):
            w.writerow([k, fam, split, title, ";".join(sorted(labels)), *old, *new])
    oldrank, newrank = rankings(base), rankings(score)
    with (out/"specialist-ranks.tsv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["md5","split","title","positive","rank_before","rank_after","candidate_winner"])
        for i, labels in enumerate(c.labels):
            for axis in sorted(labels):
                j = PRIMARY.index(AXES.index(axis))
                w.writerow([c.keys[i],c.split[i],c.titles[i],axis,oldrank[i,j],newrank[i,j],
                            AXES[PRIMARY[score[i,list(PRIMARY)].argmax()]]])
    source = keyed(lines("radar-v53-source/v52/charts-v52.tsv"))
    catalog = "".join(k+"\t"+"\t".join([*(f"{v:.2f}" for v in row),*source[k][8:]])+"\n"
                      for k,row in zip(c.keys,score)).encode()
    (out/"charts-v53.tsv").write_bytes(catalog)
    report["catalog_sha256"] = hashlib.sha256(catalog).hexdigest()
    (out/"pattern-summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    c = Cohort()
    with tempfile.TemporaryDirectory() as tmp:
        evaluate(c, table(c, Path(tmp)), args.out)
