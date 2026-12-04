"""개발 곡군의 가려진 공개값으로 BEST 보조 난도의 신뢰도를 추정한다."""
import argparse
import csv
import gzip
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
V53 = HERE.parents[1]
sys.path.insert(0, str(V53 / "fingering"))
from players_fit import ability, borrowed
from cohort import Cohort
from fit_gauge import latent
from paired import load as observations
from player_check import MAPPING, checked, official_entries

SIZES = {"random100": 100, "random200": 200, "random500": 500,
         "few_anchors200": 200, "many_anchors200": 200}
GAUGES = ("easy", "hard")
DRAWS = 2
SEED = 531217


def read_dev_table():
    with gzip.open(V53 / "generalize/results/lamps.tsv.gz", "rt") as f:
        rows = [r for r in csv.DictReader(f, delimiter="\t") if r["development"] == "1"]
    ids = [r["md5"] for r in rows]
    y = np.array([[float(r["reference_" + g].replace("NA", "nan")) for g in GAUGES] for r in rows])
    return ids, y


def read_inputs(inputs):
    ids, y = read_dev_table()
    cohort = Cohort()
    family_by_id = dict(zip(cohort.keys, cohort.family))
    family = np.array([family_by_id[k] for k in ids])
    fold = np.array([int(hashlib.sha256(f.encode()).hexdigest()[:8], 16) % 5 for f in family])
    if (len(ids), len(np.unique(family)), *np.isfinite(y).sum(0)) != (2027, 1396, 991, 981):
        raise ValueError("개발 표본이 기존 고정 분할과 다름")
    entries = official_entries(inputs / "entries.json")
    slopes = np.array([entries[k]["chartDiscrimination"] if k in entries else 0. for k in ids])
    difficulties = np.array([[entries[k]["clearDifficulty"][g] if np.isfinite(y[n, j]) else 0.
                              for j, g in enumerate(GAUGES)] for n, k in enumerate(ids)])
    mapping = np.array(json.loads(checked(inputs / "mapping.json", MAPPING)))
    keys, u, i, lamp = observations(inputs / "observations.zip")
    idx = {k: a for a, k in enumerate(ids)}
    item = np.array([idx.get(k, -1) for k in keys], dtype=np.int32)[i]
    keep = item >= 0
    return y, family, fold, slopes, difficulties, mapping, u[keep], item[keep], lamp[keep]


def sampled_groups(u, item, counts, selected, rng):
    common = selected[item] & (counts[0][u] >= 8) & (counts[1][u] >= 8)
    order = np.flatnonzero(common)
    order = order[np.argsort(item[order], kind="stable")]
    blocks = np.split(order, np.flatnonzero(np.diff(item[order])) + 1)
    support = np.minimum(*counts)
    samples = {k: [] for k in SIZES}
    for block in blocks:
        if len(block) < min(SIZES.values()):
            continue
        shuffled = rng.permutation(block)
        for case in ("random100", "random200", "random500"):
            if len(block) >= SIZES[case]:
                samples[case].append(shuffled[:SIZES[case]])
        if len(block) >= 400:
            # 동점은 위 무작위 순서를 보존한다. 관측이 적은/많은 사람의 절반씩 비교한다.
            ranked = shuffled[np.argsort(support[u[shuffled]], kind="stable")]
            for case, pool in [("few_anchors200", ranked[:len(block)//2]),
                               ("many_anchors200", ranked[-(len(block)//2):])]:
                samples[case].append(rng.choice(pool, 200, replace=False))
    return {k: np.concatenate(v) for k, v in samples.items()}


def extract(d, focus, people, items, passed, skill):
    """공개값이나 곡 번호 없이 추정 가능한 표본 구성과 관측 정보."""
    strength, counts = skill
    pred, n, ok, slope, info = borrowed(d, people, items, passed, focus, strength, counts)
    good = np.flatnonzero(np.isfinite(pred))
    profile = strength[people]
    def mean(a):
        return np.bincount(items, weights=a, minlength=len(focus))[good] / n[good]
    mean_theta = mean(profile)
    sd = np.sqrt(np.maximum(mean(profile**2) - mean_theta**2, 0))
    pass_rate = ok[good] / n[good]
    # 정보량은 기존 추정기가 고정된 기울기에서 계산한 값. 구간 폭의 참값으로 쓰지 않는다.
    # local_scale은 잠재 지력 단위의 작은 차이를 별 단위로 옮기는 기존 선형 구간의 기울기.
    segment = np.clip(np.floor(pred[good]).astype(int) - 1, 0, len(d["m"]) - 2)
    local_scale = 1 / np.diff(d["m"])[segment]
    features = np.column_stack([
        np.log(n[good]), np.log1p(mean(counts[people])), sd,
        np.log((ok[good] + .5) / (n[good] - ok[good] + .5)), pass_rate*(1-pass_rate),
        slope[good], np.log1p(info[good]), local_scale / np.sqrt(info[good]),
        np.abs(mean_theta - latent(pred[good], d["m"])) / sd,
    ])
    if not np.isfinite(features).all():
        raise ValueError("표본 특징에 비유한 값")
    return good, features, pred[good], np.flatnonzero(n)


def collect(data, outer):
    y, family, fold, slopes, difficulty, mapping, u, item, lamp = data
    roles = (fold - outer) % 5
    anchor, calibration, evaluation = np.isin(roles, [1, 2]), np.isin(roles, [3, 4]), roles == 0
    groups = [set(family[role]) for role in (anchor, calibration, evaluation)]
    if any(groups[a] & groups[b] for a, b in [(0, 1), (0, 2), (1, 2)]):
        raise ValueError("곡군 중복")
    skill = []
    for j in range(2):
        train = anchor & np.isfinite(y[:, j])
        skill.append(ability(u, item, lamp >= 2+2*j, slopes, difficulty[:, j], train))
    records = []
    eligibility = []
    for draw in range(DRAWS):
        grouped = sampled_groups(u, item, [s[1] for s in skill], ~anchor,
                                 np.random.default_rng(SEED + outer * DRAWS + draw))
        for case, selected in grouped.items():
            for j in range(2):
                good, X, estimate, eligible = extract({"m": mapping}, ~anchor, u[selected], item[selected],
                                                       lamp[selected] >= 2+2*j, skill[j])
                for rated in (False, True):
                    mask = evaluation & (np.isfinite(y[:, j]) == rated)
                    eligibility.append([draw, case, j, rated, int(mask.sum()), int(mask[eligible].sum()),
                                        int(mask[good].sum())])
                for idx, features, p in zip(good, X, estimate):
                    records.append((idx, family[idx], bool(evaluation[idx]), draw, case, j,
                                    y[idx, j], p, features))
    return records, eligibility


def training_weights(ids):
    _, index, repeats = np.unique(ids, return_inverse=True, return_counts=True)
    return 1. / repeats[index]


def ridge(train, x, y, ids):
    """같은 차분의 배치/재추출이 차분 수를 늘리지 않게 동일 차분 총 가중치를 1로 둔다."""
    weights = training_weights(ids)
    mean = np.average(train, axis=0, weights=weights)
    sd = np.sqrt(np.average((train-mean)**2, axis=0, weights=weights))
    sd[sd < 1.e-8] = 1
    z = (train - mean) / sd
    bias = np.average(y, weights=weights)
    coefficients = np.linalg.solve(z.T @ (z*weights[:, None]) + np.eye(z.shape[1]),
                                   z.T @ (weights*(y-bias)))
    return bias + (x-mean)/sd @ coefficients


def evaluate(records):
    idx, family, evaluation, draw, case, gauge, truth, proxy, X = zip(*records)
    idx, family, evaluation, draw, case, gauge, truth, proxy, X = map(
        np.asarray, (idx, family, evaluation, draw, case, gauge, truth, proxy, X))
    output = []
    fits = []
    for j, g in enumerate(GAUGES):
        train = ~evaluation & np.isfinite(truth) & (gauge == j) & np.char.startswith(case, "random")
        test = evaluation & (gauge == j)
        if set(family[train]) & set(family[test]):
            raise ValueError("신뢰도 적합과 검증의 원곡군 중복")
        error = proxy[train] - truth[train]
        target = np.abs(error)
        # 비교 후보를 평가 전에 고정한다. 양쪽 모두 오차 크기만 예측한다.
        base = ridge(X[train, :1], X[test, :1], target, idx[train])
        rich = ridge(X[train], X[test], target, idx[train])
        fits.append([g, np.unique(idx[train]).size, np.unique(family[train]).size,
                     np.unique(idx[test & np.isfinite(truth)]).size])
        for row in zip(idx[test], family[test], draw[test], case[test], gauge[test],
                       truth[test], proxy[test], base, rich):
            output.append(row)
    return output, fits


def coverage_weights(scores, fraction):
    # 경계에 동점인 표본에 남은 비율을 균등 배분한다. 기록 수가 같으면 무작위 선택의 기댓값.
    mass = fraction * len(scores)
    cut = np.sort(scores)[int(np.ceil(mass)) - 1]
    weights = (scores < cut).astype(float)
    equal = scores == cut
    weights[equal] = (mass - weights.sum()) / equal.sum()
    return weights


def aggregate(folds):
    all_rows, fit_rows, elig = [], [], []
    for outer, fold in enumerate(folds):
        report, fits = evaluate(fold[0])
        all_rows += [(outer, *row) for row in report]
        fit_rows += [[outer, *r] for r in fits]
        elig += fold[1]
    outer, idx, family, draw, case, gauge, truth, proxy, base, rich = map(np.asarray, zip(*all_rows))
    errors = proxy-truth
    summary = []
    for j, g in enumerate(GAUGES):
        for scenario in SIZES:
            t = (case == scenario) & (gauge == j) & np.isfinite(truth)
            e = errors[t]
            for model, scores in [("records", base[t]), ("composition", rich[t])]:
                # 순위는 같은 추출 조건, 외부 fold, 추출 반복 안에서만 정한다.
                for fraction in [1., .8, .5]:
                    w = np.zeros(len(e))
                    for f in range(5):
                        for repeat in range(DRAWS):
                            group = (outer[t] == f) & (draw[t] == repeat)
                            w[group] = coverage_weights(scores[group], fraction)
                    summary.append([g, scenario, model, fraction, len(np.unique(idx[t])), len(e),
                                    *np.round([np.average(e, weights=w), np.average(abs(e), weights=w),
                                               np.average(abs(abs(e)-scores), weights=w)], 6)])
    status = []
    for j, g in enumerate(GAUGES):
        for scenario in SIZES:
            for rated in (False, True):
                group = [row[4:] for row in elig if row[1:4] == [scenario, j, rated]]
                counts = np.sum(group, axis=0).tolist()
                ok = (case == scenario) & (gauge == j) & (np.isfinite(truth) == rated)
                status.append([g, scenario, "rated" if rated else "unrated", *counts,
                               round(float(np.mean(rich[ok])), 6) if np.any(ok) else None])
    metrics = []
    for scenario in SIZES:
        t = (case == scenario) & np.isfinite(truth)
        signed = {(int(k), int(d), int(j)): float(v) for k, d, j, v in
                  zip(idx[t], draw[t], gauge[t], errors[t])}
        paired = [(k, d) for k, d, j in signed if j == 0 and (k, d, 1) in signed]
        a = np.array([[signed[k, d, j] for j in range(2)] for k, d in paired])
        for name, v in zip((*GAUGES, "gap"), (a[:, 0], a[:, 1], a[:, 1]-a[:, 0])):
            metrics.append([scenario, name, len(set(k for k, d in paired)), len(v),
                            *np.round([v.mean(), abs(v).mean(), np.median(abs(v)),
                                       np.quantile(abs(v), .90), abs(v).max()], 6)])
    paired_groups = []
    signed = {(int(k), int(d), int(j), c): float(v) for k, d, j, c, v in
              zip(idx, draw, gauge, case, errors) if np.isfinite(v)}
    for alternative in ("random100", "random500", "few_anchors200", "many_anchors200"):
        common = [(k, d) for k, d, j, c in signed if j == 0 and c == "random200" and
                  all((k, d, g, variant) in signed for g in (0, 1) for variant in ("random200", alternative))]
        for sample in ("random200", alternative):
            a = np.array([[signed[k, d, j, sample] for j in range(2)] for k, d in common])
            for name, v in zip((*GAUGES, "gap"), (a[:, 0], a[:, 1], a[:, 1]-a[:, 0])):
                paired_groups.append([alternative, sample, name, len(set(k for k, d in common)), len(v),
                                      round(v.mean(), 6), round(abs(v).mean(), 6)])
    return {
        "same_charts": [["comparison", "sample", "target", "distinct_charts", "paired_draws", "bias", "mae"],
                        *paired_groups],
        "fits": [["outer", "gauge", "cal_charts", "cal_families", "test_rated_charts"], *fit_rows],
        "coverage": [["gauge", "sample", "risk_model", "kept_fraction", "distinct_charts", "draws",
                      "proxy_bias", "proxy_mae", "risk_estimate_mae"], *summary],
        "eligibility": [["gauge", "sample", "labels", "chart_draws", "enough_common_players",
                         "estimable", "mean_estimated_absolute_error"], *status],
        "paired": [["sample", "target", "distinct_charts", "paired_draws", "bias", "mae", "median", "p90",
                    "max"], *metrics],
    }


def cache_path(scratch):
    digest = hashlib.sha256()
    for path in [Path(__file__), V53 / "fingering/players_fit.py", V53 / "tempo/fit_gauge.py",
                 V53 / "research/cohort.py", V53 / "research/player_check.py", V53 / "tempo/paired.py",
                 V53 / "generalize/results/lamps.tsv.gz"]:
        digest.update(path.read_bytes())
    import scipy
    digest.update(f"{sys.version};{scipy.__version__};{np.__version__}".encode())
    return scratch / digest.hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("inputs", "scratch", "out"):
        p.add_argument("--" + arg, type=Path, required=True)
    args = p.parse_args()
    root = V53.parent
    if args.scratch.resolve().is_relative_to(root):
        p.error("개인 중간 자료는 저장소 밖 scratch 경로가 필요합니다")
    data = read_inputs(args.inputs)
    # 원자료는 read_inputs에서 고정 SHA로 확인한다. 재사용 키는 관련 계산 소스와 분할표까지 포함한다.
    private = cache_path(args.scratch)
    private.mkdir(mode=0o700, parents=True, exist_ok=True)
    folds = []
    for outer in range(5):
        file = private / f"fold-{outer}.npz"
        if not file.exists():
            records, elig = collect(data, outer)
            with tempfile.NamedTemporaryFile(dir=private, suffix=".npz", delete=False) as dst:
                np.savez_compressed(dst, **{f"col{k}": v for k, v in enumerate(zip(*records))},
                                    eligibility=json.dumps(elig))
                tmp = dst.name
            os.replace(tmp, file)
            print(f"개발 교차검증 {outer+1}/5 중간 계산 저장", flush=True)
        with np.load(file, allow_pickle=False) as src:
            records = list(zip(*(src[f"col{i}"] for i in range(9))))
            folds.append((records, json.loads(str(src["eligibility"]))))
    result = aggregate(folds)
    args.out.mkdir(parents=True, exist_ok=True)
    for key, rows in result.items():
        with tempfile.NamedTemporaryFile("w", dir=args.out, encoding="utf8", delete=False) as dst:
            csv.writer(dst, delimiter="\t", lineterminator="\n").writerows(rows)
            tmp = dst.name
        os.replace(tmp, args.out / (key+".tsv"))


if __name__ == "__main__":
    main()
