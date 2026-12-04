"""원곡이 분리된 실제 7키 설명 대조쌍에서 세 역할의 가산 가격을 추정한다."""
import argparse
import csv
import fcntl
import hashlib
import importlib.util
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.optimize import brentq
from scipy.special import expit

HERE = Path(__file__).resolve().parent
LEGACY = HERE.parents[1] / "jackruns/model/train.py"
spec = importlib.util.spec_from_file_location("jackrun_boundaries", LEGACY)
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)
AXES = legacy.AXES
TARGETS = (1, 4, 3)
ROLES = ("short_handoff", "chord_core", "long_anchor")
RAW = ("tech_raw", "chord_raw", "jack_raw")
KINDS = ({"short_explicit"}, {"simultaneous_unsized"}, {"vertical_unsized", "vertical_table_unsized"})
REGULARIZATION = (0.02, 0.10, 0.50, 2.50)


def hash_fold(family):
    h = hashlib.sha256(("jackroles:01:" + family).encode()).digest()
    return int.from_bytes(h, "big") % 4


def data(private):
    d = private / "radarlearn-20261204/data"
    old = private / "jackruns-20261204/model"
    new = private / "jackroles-20261204"
    reference = private / "radarlearn-20261204/returns/real.npz"
    original = np.load(reference, allow_pickle=False)
    keys = list(map(str, original["md5"]))
    external = legacy.read(old / "external-raw.tsv")
    keys += [r["md5"] for r in external]
    baseline = np.vstack([original["axis"], [[float(r[a]) for a in AXES] for r in external]])
    displayed = np.floor(baseline * 100 + .5) / 100
    locations = {md: i for i, md in enumerate(keys)}
    if len(locations) != 7188:
        raise ValueError("중복 또는 누락된 7키 원본")
    raw_file = new / "baseline/raw-s.tsv"
    feature_file = new / "features.tsv"
    arrays = []
    for path, columns in ((raw_file, RAW), (feature_file, ROLES)):
        source = {r["md5"]: r for r in legacy.read(path)}
        if set(source) != set(keys):
            raise ValueError(f"물리 원본 집합 불일치 {path}")
        values = np.array([[float(source[md][k]) for k in columns] for md in keys])
        if not np.isfinite(values).all() or np.any(values < 0):
            raise ValueError(f"무효 입력 {path}")
        arrays.append(values)
    raw, motion = arrays
    if np.abs(np.floor(raw * 100 + .5) / 100 - displayed[:, TARGETS]).max() > 1e-8:
        raise ValueError("세 역할의 S raw 및 실제 표시 불일치")
    product = displayed.copy()
    product[:, TARGETS] = raw
    train, select, _ = legacy.cohorts(d)
    members = train | select
    family = np.array([members.get(md, {}).get("family", "") for md in keys])
    names = np.array(keys)
    if set(family[[locations[m] for m in train]]) & set(family[[locations[m] for m in select]]):
        raise ValueError("훈련·선발 원곡 중복")
    source_folder = private / "radarlearn-20261204/jackruns/sources"
    source_files = [source_folder / "train.tsv", source_folder / "sealed-v3/select.tsv"]
    context = [[set() for _ in ROLES] for _ in keys]
    tags = np.zeros((len(keys), len(AXES)), dtype=bool)
    for role, members, file in zip(("train", "select"), (train, select), source_files):
        for r in legacy.read(file):
            md = r["md5"]
            if md not in members:
                raise ValueError("보호 원곡에 속한 해설")
            for j, kinds in enumerate(KINDS):
                if r["kind"] in kinds:
                    context[locations[md]][j].add(r["source"])
        for r in legacy.read(d / role / "labels.tsv"):
            if r["md5"] in members and r["axis"] in AXES and r["evidence"] in ("positive", "primary"):
                tags[locations[r["md5"]], AXES.index(r["axis"])] = True
    for sources in context:
        if sources[0]:
            sources[2].clear()
    files = [reference, old / "external-raw.tsv", raw_file, feature_file, *source_files, LEGACY,
             HERE / "protocol.md", Path(__file__), d / "external/old-crosswalk.tsv", d / "external/charts.tsv",
             *[d / role / file for role in ("train", "select") for file in ("charts.tsv", "labels.tsv")]]
    fingerprints = {str(f.relative_to(private) if f.is_relative_to(private) else
                        f.relative_to(HERE.parents[1])): legacy.sha(f) for f in files}
    ti = np.array([locations[m] for m in sorted(train)])
    si = np.array([locations[m] for m in sorted(select)])
    return names, family, context, tags, ti, si, motion, product, fingerprints


def group_weights(ids):
    counts = Counter(ids)
    return np.array([1 / (len(counts) * counts[i]) for i in ids])


class Panel:
    def __init__(self, ix, family, context, baseline, tags):
        self.ix = ix
        self.family = family
        self.tags = tags
        background = baseline[:, [0, 2, 5, 6, 7]].max(axis=1)
        self.pairs = []
        for j in range(len(ROLES)):
            pool = [i for i in ix if not context[i][j] and any(context[i])]
            trios = []
            for i in ix:
                if not context[i][j]:
                    continue
                eligible = (k for k in pool if family[k] != family[i] and
                            any(source & context[i][j] for source in context[k]))
                distinct = set()
                for k in sorted(eligible, key=lambda other: (abs(background[i] - background[other]), other)):
                    if family[k] not in distinct:
                        trios.append((i, k))
                        distinct.add(family[k])
                    if len(distinct) == 3:
                        break
            self.pairs.append(np.array(trios, dtype=int).reshape(-1, 2))

    def samples(self, j, axis):
        pair = self.pairs[j]
        if not len(pair):
            return np.empty(0), np.empty(0)
        pos, rival = pair.T
        per_chart = Counter(pos)
        per_family = Counter(self.family[i] for i in per_chart)
        w = np.array([1 / (len(per_family) * per_family[self.family[i]] * per_chart[i]) for i in pos])
        return axis[pos] - axis[rival], w

    def report(self, scores):
        result = {}
        for j, name in enumerate(ROLES):
            delta, weights = self.samples(j, scores[:, TARGETS[j]])
            pr = self.pairs[j]
            result[name] = dict(pairs=len(pr), positive_charts=len(set(pr[:, 0])),
                                positive_families=len(set(self.family[pr[:, 0]])))
            if len(delta):
                result[name].update(loss=float(weights @ np.logaddexp(0, -delta/100)),
                                    win=float(weights @ ((delta > 0) + .5*(delta == 0))))
        displayed = np.floor(100 * scores[self.ix] + .5) / 100
        ii, aa = np.where(self.tags[self.ix])
        rank = np.sum(displayed[ii] > displayed[ii, aa, None], axis=1)
        result["specialist_top2"] = float(group_weights(self.family[self.ix[ii]]) @ (rank < 2))
        losses = [result[name].get("loss") for name in ROLES]
        result["macro"] = float(np.mean(losses)) if None not in losses else None
        return result


def fit(panel, features, base, ridge):
    coef = []
    called = 0
    for j, axis in enumerate(TARGETS):
        dx, weights = panel.samples(j, features[:, j])
        ds, _ = panel.samples(j, base[:, axis] / 100)
        rms = np.sqrt(np.mean(features[panel.ix, j] ** 2))
        if not len(ds) or not rms:
            coef.append(0.)
            continue
        x = dx / rms

        def derivative(b):
            return -(weights @ (x * expit(-(ds + b*x)))) + 2*ridge*b

        # 도함수가 0 이상이면 0이 비음수 영역의 정확한 최적해다.
        called += 1
        optimum = 0.
        if derivative(0.) < 0:
            hi = 1.
            while derivative(hi) < 0:
                hi *= 2
            optimum = brentq(derivative, 0, hi, xtol=1e-13)
        coef.append(100 * optimum / rms)
    return coef, called


def price(base, features, coefficients):
    result = base.copy()
    result[:, TARGETS] += features * np.array(coefficients)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("private", type=Path)
    opts = ap.parse_args()
    os.umask(0o077)
    p = opts.private.resolve()
    out = p / "jackroles-20261204/model"
    (out / "fits").mkdir(parents=True, exist_ok=True)
    lock = (out / "lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    keys, family, context, tags, ti, si, motion, base, hashes = data(p)
    identity = out / "identity.json"
    if identity.is_file() and json.loads(identity.read_text()) != hashes:
        raise ValueError("재개 지문 불일치. 이전 실행은 별도 폴더에 보존하십시오.")
    legacy.write(identity, hashes)
    groups = np.array([hash_fold(family[i]) for i in ti])
    def panel(ix):
        return Panel(ix, family, context, base, tags)
    train, select = panel(ti), panel(si)
    partitions = [(panel(ti[groups != fold]), ti[groups == fold]) for fold in range(4)]
    # 각 fold에서 원곡 분리한 예측끼리만 대조하도록 OOF 쌍도 fold 내부에서만 만든다.
    oof = panel(ti)
    local = [panel(test) for _, test in partitions]
    oof.pairs = [np.concatenate([sub.pairs[j] for sub in local]) for j in range(len(ROLES))]
    pooled = np.repeat(np.sqrt((motion**2).mean(axis=1, keepdims=True)), len(ROLES), axis=1)
    trials = []
    for mode, x in (("roles", motion), ("pooled", pooled)):
        for rid, ridge in enumerate(REGULARIZATION):
            cp = out / "fits" / f"{mode}-{rid}.json"
            if cp.is_file():
                trials.append(json.loads(cp.read_text()))
                continue
            pred = base.copy()
            cv = []
            fits = 0
            for sub, test in partitions:
                b, n = fit(sub, x, base, ridge)
                pred[test] = price(base[test], x[test], b)
                cv.append(b)
                fits += n
            b, full_fits = fit(train, x, base, ridge)
            scores = price(base, x, b)
            trial = dict(mode=mode, ridge=ridge, oof=oof.report(pred), select=select.report(scores),
                         coefficients=b, fold_coefficients=cv, oof_fits=fits, full_fits=full_fits)
            legacy.write(cp, trial)
            trials.append(trial)
    chosen = {mode: min((r for r in trials if r["mode"] == mode),
                        key=lambda r: (r["oof"]["macro"], -r["ridge"])) for mode in ("roles", "pooled")}
    reference = {"oof": oof.report(base), "select": select.report(base)}
    role = chosen["roles"]
    gates = {}
    for split in reference:
        r, s = role[split], reference[split]
        gates[split] = {"macro_beats_s": r["macro"] < s["macro"] - 1e-12,
                        "macro_beats_pooled": r["macro"] < chosen["pooled"][split]["macro"] - 1e-12,
                        "specialist_retained": r["specialist_top2"] >= s["specialist_top2"] - 1e-12}
        for name in ROLES:
            gates[split][name+"_nonworse"] = r[name]["loss"] <= s[name]["loss"] + 1e-12
    scores = price(base, motion, role["coefficients"])
    rows = [dict(md5=k, **dict(zip(AXES, (format(float(v), ".17g") for v in row)))) for k, row in zip(keys, scores)]
    preds = []
    for label, part in [("predictions.tsv", rows[:6420]), ("external-predictions.tsv", rows[6420:]),
                        ("predictions-all.tsv", rows)]:
        path = out / label
        legacy.table(path, ["md5", *AXES], part)
        preds.append((label, legacy.sha(path)))
    report = dict(protocol_sha256=hashes["jackroles/model/protocol.md"], input_sha256=hashes,
                  train_charts=len(ti), train_families=len(set(family[ti])), select_charts=len(si),
                  select_families=len(set(family[si])), inputs=list(ROLES),
                  target_axes=[AXES[a] for a in TARGETS], hypotheses=2, settings=len(trials),
                  oof_axis_fits=sum(r["oof_fits"] for r in trials),
                  full_axis_fits=sum(r["full_fits"] for r in trials),
                  distinct_full_vectors=len({tuple(r["coefficients"]) for r in trials}),
                  selected=chosen, baseline=reference, development_gates=gates,
                  development_pass=all(all(v.values()) for v in gates.values()), predictions=dict(preds))
    legacy.write(out/"frozen.json", report)
    fields = ["mode", "ridge", "oof_fits", "full_fits", "oof_macro", "select_macro", *ROLES]
    legacy.table(out/"settings.tsv", fields,
                 [dict(mode=r["mode"], ridge=r["ridge"], oof_fits=r["oof_fits"], full_fits=r["full_fits"],
                       oof_macro=r["oof"]["macro"], select_macro=r["select"]["macro"],
                       **dict(zip(ROLES, r["coefficients"]))) for r in trials])
    print(json.dumps({k:report[k] for k in ("settings", "oof_axis_fits", "full_axis_fits", "development_pass", "predictions")}))
if __name__ == "__main__":
    main()
