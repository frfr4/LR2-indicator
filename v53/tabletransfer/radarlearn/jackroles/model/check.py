"""훈련 원곡에 한정한 손실 기울기·원곡 불확실성, 모든 원본의 C++ 가격을 독립 검산한다."""
import argparse
import subprocess
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.special import expit

import train as t


def check(private, cpp, revised):
    root = private / "jackroles-20261204"
    out = (root / "v2" if revised else root) / "model"
    import json
    m = json.loads((out / "frozen.json").read_text())
    keys, family, context, tags, ti, _, motion, base, identity = t.data(private)
    if revised:
        source = root / "v2/features.tsv"
        if m["identity"]["v2_features"] != t.legacy.sha(source):
            raise ValueError("수정된 동작 지문 불일치")
        by = {r["md5"]: r for r in t.legacy.read(source)}
        motion = np.array([[float(by[k][j]) for j in t.ROLES] for k in keys])
    expected = m["identity"]["v1_input_sha256"] if revised else m["input_sha256"]
    if expected != identity:
        raise ValueError("동결 후 입력 변경")
    panel = t.Panel(ti, family, context, base, tags)
    studies = {}
    for j, role in enumerate(t.ROLES):
        delta, w = panel.samples(j, motion[:, j])
        ds, _ = panel.samples(j, base[:, t.TARGETS[j]] / 100)
        rms = np.sqrt((motion[ti, j] ** 2).mean())
        # beta는 훈련 RMS 단위의 100점 가격이다.
        gradient = -delta * expit(-ds) / rms
        pairs = panel.pairs[j]
        pos = pairs[:, 0]
        ids = family[pos]
        unique = sorted(set(ids))
        rng = np.random.default_rng(1900 + j)
        family_rates = np.array([np.average(gradient[ids == f], weights=w[ids == f]) for f in unique])
        means = family_rates[rng.integers(len(unique), size=(5000, len(unique)))].mean(axis=1)
        studies[role] = dict(pairs=len(pos), positive_charts=len(set(pos)), positive_families=len(unique),
                             rms=float(rms), weighted_physical_gap_hz=float(w @ delta),
                             weighted_physical_win=float(w @ ((delta > 0) + .5*(delta == 0))),
                             loss_derivative_at_zero=float(w @ gradient),
                             derivative_family_bootstrap95=list(map(float, np.quantile(means, [.025,.975]))))

    beta = m["selected"]["roles"]["coefficients"]
    xy = np.column_stack((base[:, t.TARGETS], motion))
    data = "".join(md + "\t" + "\t".join(format(float(v), ".17g") for v in row) + "\n"
                   for md, row in zip(keys, xy))
    p = subprocess.run([cpp, *map(str, beta)], text=True, input=data, capture_output=True, check=True)
    measured = np.array([line.split("\t") for line in p.stdout.splitlines()])
    if len(measured) != len(keys) or not np.array_equal(measured[:, 0], keys):
        raise ValueError("C++ 검산 차분 불일치")
    values = measured[:, 1:].astype(float)
    records = t.legacy.read(out / "predictions-all.tsv")
    ordered = np.array([[float(r[t.AXES[a]]) for a in t.TARGETS] for r in records])
    err = np.abs(values - ordered)
    if err.max() > 1e-9:
        raise ValueError("C++ 독립 계산과 동결 자료 불일치")
    fits = [json.loads(f.read_text()) for f in sorted((out/"fits").glob("*.json"))]
    coefficients = np.array([coef for rec in fits for coef in rec["fold_coefficients"]])
    report = dict(training=studies, cpp_rows=len(keys), raw_max_abs_delta=float(err.max()),
                  display_mismatches=int(np.any(np.floor(100*values+.5) != np.floor(100*ordered+.5),axis=1).sum()),
                  positive_fold_coefficients=dict(zip(t.ROLES,map(int,(coefficients>0).sum(axis=0)))),
                  unique_fold_vectors=len(set(map(tuple, coefficients))),
                  charts_with_changed_product_values=int(np.any(values != base[:,t.TARGETS],axis=1).sum()),
                  predicted_sha256=t.legacy.sha(out/"predictions-all.tsv"))
    t.legacy.write(out/"checks.json",report)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private",type=Path)
    parser.add_argument("cpp",type=Path)
    parser.add_argument("--v2", action="store_true", help="순환 반주 교정 후 동결 검산")
    a=parser.parse_args()
    check(a.private.resolve(),a.cpp.resolve(),a.v2)
