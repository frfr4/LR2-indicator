"""Rebuild E, compare the native and fitted paths, and summarize held-family predictions."""
import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np

from data import HERE, NAMES, PRIMARY, V53, Data, keyed
from fit import fit, predict, cross_validate, roles
from audit import write


def evaluate(scores, expected, support):
    known = expected.any(1)
    joint = expected.sum(1) > 1
    wins = scores.argmax(1)
    strong = scores >= .8*scores.max(1, keepdims=True)
    idx = np.arange(len(wins))
    with_support = known & support.any(1)
    weakest_primary = np.min(np.where(expected, scores, np.inf), axis=1, keepdims=True)
    ordered = (~support | (scores < weakest_primary)).all(1)
    return dict(n=int(known.sum()), exact_all=int((known & (expected == strong).all(1)).sum()),
                ranked=int((with_support & ordered).sum()), with_support=int(with_support.sum()), winner=int(expected[idx, wins].sum()),
                secondary_first=int((known & support[idx, wins]).sum()),
                joint=int(joint.sum()), covered=int((joint & (~expected | strong).all(1)).sum()),
                exact=int((joint & (expected == strong).all(1)).sum()),
                strong_recall={name: [int((expected[:, j] & strong[:, j]).sum()), int(expected[:, j].sum())]
                               for j, name in enumerate(NAMES)})


def check_game(data, scores, outputs):
    source = V53 / "etterna/results/charts-v53d.tsv.gz"
    with gzip.open(source, "rt") as f:
        d = keyed(f.read().splitlines())
    for path in outputs:
        played = keyed(path.read_text().splitlines())
        if played.keys() != data.events.keys():
            raise ValueError("Missing direct comparisons " + str(path))
        for md, values in played.items():
            target = list(scores[data.index[md]])
            if len(values) > 8:
                target += [float(d[md][12]), float(d[md][11])]
            np.testing.assert_array_equal(np.array(values[:len(target)], float), target, err_msg=md)
    return d


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("features")
    parser.add_argument("replay")
    parser.add_argument("--check", type=Path, nargs="+", default=[])
    args = parser.parse_args()
    data = Data()
    raw = data.replay(args.features)
    scores = data.replay(args.replay)
    assert scores.shape == (6238, 8) and np.isfinite(scores).all() and scores.min() >= 0
    np.testing.assert_array_equal(scores[:, [5, 7]], data.d[:, [5, 7]])
    np.testing.assert_array_equal(scores[:, PRIMARY].max(1), data.d[:, PRIMARY].max(1))
    np.testing.assert_array_equal(scores[:, 6] == 0, data.d[:, 6] == 0)
    d = check_game(data, scores, args.check)
    refit = fit(data, raw[:, :38], data.reviewed)
    np.testing.assert_array_equal(predict(data, raw, refit), scores[:, PRIMARY])
    cross, masked, folds = cross_validate(data, raw)
    r = data.reviewed
    primary, secondary, _ = roles(data)
    truth, assist = primary[r], secondary[r]
    predictions = {"D": data.d[r][:, PRIMARY], "E": scores[r][:, PRIMARY], "E_group_cv": cross}
    folder = HERE / "results"
    folder.mkdir(exist_ok=True)
    summary = {"records": len(data.keys), "timed": len(data.events),
               "reviewed_families": len(set(data.c.family[r])), "reviewed": len(r)}
    for name, values in predictions.items():
        summary[name] = evaluate(values, truth, assist)
        hard26 = np.array([data.votes[i][0].startswith("26-") for i in r])
        summary[name]["hard26"] = evaluate(values[hard26], truth[hard26], assist[hard26])["winner"]

    def axes(values):
        return "+".join(NAMES[j] for j in np.argsort(-values) if values[j] >= .8*values.max())

    # Masked and actual views use identical assignments and training families.
    summary["E_summary_cv"] = evaluate(masked, truth, assist)
    summary["E_summary_cv"]["hard26"] = evaluate(masked[hard26], truth[hard26], assist[hard26])["winner"]
    rows = []
    for j, i in enumerate(r):
        code, top, second, note = data.votes[i]
        values = [a[j] for a in predictions.values()]
        rows.append([code, data.keys[i], "+".join(top), "+".join(second), note, folds[j],
                     *[NAMES[a.argmax()] for a in values], *[axes(a) for a in values], *values[1], *values[2],
                     NAMES[masked[j].argmax()], axes(masked[j])])
    write(folder / "judgments.tsv",
          ["id", "md5", "primary", "secondary", "memo", "fold", *predictions,
           *[name+"_strong" for name in predictions], *NAMES, *["cv_"+name for name in NAMES],
           "E_summary_cv", "E_summary_cv_strong"], rows)

    labels = np.array([[name in tags for name in NAMES] for tags in data.c.labels])
    other = ~np.isin(data.c.family, data.c.family[r])
    checks = []
    for split, take in (("other_families", other), ("holdout_other", other & (data.c.split=="holdout")),
                        ("timed_other", other & data.timed), ("summary_other", other & ~data.timed)):
        for name, matrix in (("D", data.d), ("E", scores)):
            values = matrix[:, PRIMARY]
            strong = values >= .8*values.max(1, keepdims=True)
            for k, axis in enumerate(NAMES):
                eligible = take & labels[:, k]
                checks.append([split, name, axis, eligible.sum(), (eligible & (values.argmax(1)==k)).sum(),
                               (eligible & strong[:, k]).sum()])
            pair = take & (labels.sum(1) == 2)
            checks.append([split, name, "both", pair.sum(), "", (pair & (~labels | strong).all(1)).sum()])
    write(folder / "specialists.tsv", ["group", "model", "axis", "n", "first", "strong"], checks)
    # Official HARD / observed player counts are used only for diagnostics.
    level = np.array([float(row["hard"] or "nan") for row in data.rows])
    players = np.array([int(row["players"]) for row in data.rows])
    bands = []
    for b in range(3, 27):
        same = (level >= b) & (level < b+1)
        for population, take in (("all", same), ("1000+", same & (players >= 1000))):
            for name, matrix in (("D", data.d), ("E", scores)):
                group = matrix[take]
                counts = np.bincount(group[:, PRIMARY].argmax(1), minlength=6)
                median = round(float(np.median(group.max(1))), 2) if len(group) else ""
                bands.append([b, population, name, len(group), data.timed[take].sum(), median, *counts])
    write(folder / "hard-bands.tsv", ["HARD", "players", "model", "n", "timed", "peak_median", *NAMES], bands)

    with gzip.open(V53 / "research/results/player-chart-check.csv.gz", "rt") as f:
        population = list(csv.DictReader(f))
    for lamp in ("easy", "hard"):
        records = [row for row in population if row["lamp"] == lamp and row["md5"] in data.index]
        total = sum(int(row["records"]) for row in records)
        summary[lamp+"_players"] = dict(charts=len(records), observations=total,
            successes=sum(int(row["observed_successes"]) for row in records),
            estimated=sum(float(row["chart_expected"]) for row in records))
    with (V53 / "risk/results/high-support-outliers.tsv").open() as f:
        outliers = list(csv.DictReader(f, delimiter="\t"))
    for row in outliers:
        assert scores[data.index[row["md5"]]].max() == float(row["peak8"])
    summary["preserved_peak_outliers"] = len(outliers)
    body = []
    for md, values, timed in zip(data.keys, scores, data.timed):
        mode = "timed" if timed else "summary"
        body.append("\t".join([md, *[f"{v:.2f}" for v in values], *d[md][8:], mode]) + "\n")
    encoded = "".join(body).encode()
    assert len(encoded.splitlines()) == len(data.keys)
    assert all(len(line.split("\t")) == 15 for line in body)
    summary["catalog_sha256"] = hashlib.sha256(encoded).hexdigest()
    summary["winners"] = {name: dict(Counter(NAMES[k] for k in a[:, PRIMARY].argmax(1)))
                           for name, a in (("D", data.d), ("E", scores))}
    (folder / "charts-v53e.tsv.gz").write_bytes(gzip.compress(encoded, mtime=0))
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
