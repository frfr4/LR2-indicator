"""Train motion-based attribution signals on previously measured, development-only chart families."""
import csv
import gzip
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "research"))
from cohort import Cohort

EXAMPLES = ("cbc08ef2b41334af24e7ddd8e350d7f8", "901c5435b3a1a3bee3d078f265ed3d48")

# Previously inspected regression families are also kept out of every fit.
REGRESSIONS = ("afc2ca303065298c51f43f249e26ebff", "330913db5edca6306dbd0443e351bb91")

def features(m):
    # The 120 spectra start at physical input 48, after the first 117 export53 fields.
    pressure = np.expm1(m[:, 165:285]).reshape(-1, 3, 8, 5)
    levels = pressure[:, :, :, 1:4].mean(axis=1)
    shares = levels[:, 1:] / np.maximum(.01, levels[:, :1])
    heads = np.maximum(.01, m[:, 22])
    stream = np.column_stack((shares.reshape(len(m), -1), m[:, 22],
                              m[:, 17] / np.maximum(1, m[:, 16]), m[:, 10] / np.maximum(1, m[:, 16]),
                              m[:, 116] / heads, m[:, 40] / heads, m[:, 46] / heads))
    deck = m[:, 57:93].reshape(-1, 6, 6)[:, :, 1:5]
    relative = deck / np.maximum(.1, m[:, None, 22:26])
    scratch = np.column_stack((relative.reshape(len(m), -1), deck.reshape(len(m), -1)))
    jack = np.column_stack((stream, m[:, 106:112]/heads[:, None],
                            m[:, 33:39]/np.maximum(1., m[:, 21:27])))
    return np.log1p(stream), np.log1p(scratch), np.log1p(jack)


def fit():
    c = Cohort()
    with gzip.open(HERE.parent / "compound/results/charts.tsv.gz", "rt") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    assert [r["md5"] for r in rows] == c.keys
    family = c.family[[c.keys.index(md) for md in (*EXAMPLES,*REGRESSIONS)]]
    train = (c.split == "development") & ~np.isin(c.family, family)
    keyboard, deck, restrike = features(c.motion)
    # One specialist registration is weak relative evidence. Multi-registered charts stay ambiguous.
    preference = np.array([int("NOTES" in tags) - int("DELAY" in tags) for tags in c.labels])
    reviewed = np.array([bool(r["community_mentions"] or tags) for r, tags in zip(rows, c.labels)])
    scratch = np.array(["SCRATCH" in set(r["community_mentions"].split(",")) | tags for r, tags in zip(rows, c.labels)])
    jack = np.array(["JACK" in set(r["community_mentions"].split(",")) | tags for r, tags in zip(rows, c.labels)])
    lines = ["#pragma once", "#include <array>", "namespace chart_radar::v53::etterna {"]
    counts = {}
    for name, x, use, y, reg in (("chordstream", keyboard, train & (preference != 0), preference > 0, .2),
                                 ("platter", deck, train & reviewed, scratch, .1),
                                 ("jack", restrike, train & reviewed, jack, .1)):
        model = make_pipeline(StandardScaler(), LogisticRegression(C=reg, class_weight="balanced", max_iter=3000))
        model.fit(x[use], y[use])
        scaler, clf = model.steps[0][1], model.steps[1][1]
        weights = clf.coef_[0] / scaler.scale_
        bias = clf.intercept_[0] - weights @ scaler.mean_
        np.testing.assert_allclose(x @ weights + bias, model.decision_function(x), atol=1.e-10)
        numbers = ", ".join(format(float(v), ".17g") for v in [bias, *weights])
        lines.append(f"inline constexpr std::array<double,{len(weights)+1}> {name}Weights{{{numbers}}};")
        counts[name] = {"positive": int(y[use].sum()), "comparison": int((~y[use]).sum())}
    lines.append("}")
    return "\n".join(lines) + "\n", counts


if __name__ == "__main__":
    weights, counts = fit()
    (HERE / "etterna_weights.hpp").write_text(weights)
    print(counts)
