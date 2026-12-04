"""관측 구성에 따른 보조 자료 가중치를 S의 동일한 개발 곡군 교차검증에서 비교한다."""
import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

import study
from study import GAUGES, V53, csv, ridge
from fit_s import BLEND, MODEL
from search import design, infer, learn, predict
sys.path.insert(0, str(V53 / "rounds"))
from batch import reference


def confidence(records, dev_ids, train_ids, gauge):
    idx, family, test, draw, case, g, y, proxy, X = map(np.asarray, zip(*records))
    random = np.char.startswith(case, "random") & ~test & (g == gauge)
    cal = random & np.isfinite(y)
    mask = random & ~np.isfinite(y)
    if not set(dev_ids[idx[random]]).issubset(train_ids):
        raise ValueError("평가 곡군의 관측 사용")
    risk = ridge(X[cal], X[mask], np.abs(y[cal]-proxy[cal]), idx[cal])
    # 각 차분은 확보한 무작위 표본 중 가장 큰 크기를 사용한다. 그 크기의 두 번 추출을 평균한다.
    by_id = {}
    for i, size, error in zip(idx[mask], np.exp(X[mask, 0]).round().astype(int), risk):
        by_id.setdefault(i, {}).setdefault(size, []).append(error)
    return {dev_ids[i]: (max(values), np.mean(values[max(values)])) for i, values in by_id.items()}


def translate_info(aux, factor):
    # 기존 S의 대각 계수 (1+60/info)/aux_weight에 정확히 1/factor를 곱한다.
    # 기록 수, 보조 정답, 손동작 특징과 실제 사용 인원은 보존한다.
    data = aux.copy()
    valid = np.isfinite(data[:, 0]) & (factor != 1.)
    data[valid, 2] = 60. / ((1. + 60./data[valid, 2])/factor[valid] - 1.)
    return data


def fit_fold(d, raw, folder, outer):
    dev, gfold, ids = d["dev"], d["fold"], d["md"]
    train = dev & (gfold != outer)
    test = dev & ~train
    if set(d["family"][train]) & set(d["family"][test]):
        raise ValueError("곡군 분리 실패")
    prediction = {model: [] for model in ("S", "matched", "composition")}
    reports = []
    with np.load(folder / f"s_aux_{outer}.npz") as a:
        for j, gauge in enumerate(GAUGES):
            aux = a[gauge]
            if np.any(np.isfinite(aux[~train, 0])):
                raise ValueError("S 보조값에 개발 분할 밖 정답이 존재")
            risks = confidence(raw, ids[dev], set(ids[train]), j)
            X = design(d, j, MODEL)
            weights = np.ones(len(ids))
            size = np.zeros(len(ids), dtype=int)
            for i in np.flatnonzero(train & np.isfinite(aux[:, 0])):
                if ids[i] in risks:
                    size[i], r = risks[ids[i]]
                    weights[i] = 1. / (1. + max(0., r)**2)
            # 표본 크기가 같은 보조자료의 평균 배율을 맞춘 대조군을 둔다.
            matched = weights.copy()
            for n in np.unique(size[size > 0]):
                matched[size == n] = weights[size == n].mean()
            for model, factor in [("S", np.ones(len(ids))), ("matched", matched), ("composition", weights)]:
                fitted = learn(*X, d["F"][j], j, MODEL, d["pop"], d["Y"][:, j], train, d["m"],
                               translate_info(aux, factor), d["Y"][:, 1] if j == 0 else None)
                prediction[model].append(infer(X[0][test], d["F"][j, test], fitted, MODEL))
            reports.append([outer, gauge, int(np.isfinite(aux[:, 0]).sum()), int((size > 0).sum()),
                            np.round(weights[size > 0].mean(), 6)])
    return {m: predict(v, d["m"], *BLEND) for m, v in prediction.items()}, reports


def paired_ci(delta, fam, seed):
    _, groups = np.unique(fam, return_inverse=True)
    sums = np.bincount(groups, weights=delta)
    counts = np.bincount(groups)
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(10):
        sample = rng.integers(0, len(sums), size=(200, len(sums)))
        values.extend(sums[sample].sum(1)/counts[sample].sum(1))
    return np.quantile(values, [.025, .975])


def risk_difference(cached):
    # 각 차분의 두 추출과 같은 원곡군의 차분들을 묶어 재표집한다.
    grouped = {j: [] for j in range(2)}
    for outer in range(5):
        with np.load(cached / f"fold-{outer}.npz", allow_pickle=False) as file:
            raw = list(zip(*(file[f"col{i}"] for i in range(9))))
        records, _ = study.evaluate(raw)
        for j in range(2):
            for draw in range(study.DRAWS):
                sample = [r for r in records if r[2:5] == (draw, "random200", j) and np.isfinite(r[5])]
                _, fam, _, _, _, y, p, base, rich = map(np.asarray, zip(*sample))
                a = study.coverage_weights(base, .8)
                b = study.coverage_weights(rich, .8)
                grouped[j].extend(zip(fam, abs(y-p)*a, a, abs(y-p)*b, b))
    result = []
    for j, rows in grouped.items():
        family, ea, wa, eb, wb = map(np.asarray, zip(*rows))
        families, ids = np.unique(family, return_inverse=True)
        a, na, b, nb = (np.bincount(ids, weights=col) for col in (ea, wa, eb, wb))
        rng = np.random.default_rng(study.SEED)
        draws = rng.integers(0, len(families), size=(2000, len(families)))
        delta = b[draws].sum(1)/nb[draws].sum(1) - a[draws].sum(1)/na[draws].sum(1)
        result.append([GAUGES[j], len(families), len(rows), *np.round(
            [b.sum()/nb.sum()-a.sum()/na.sum(), *np.quantile(delta, [.025, .975])], 6)])
    return result


def evaluate(d, predictions):
    y = d["Y"][d["dev"]]
    fam = d["family"][d["dev"]]
    def targets(v):
        cents = np.rint(v * 100)
        return np.column_stack((cents, cents[:, 1]-cents[:, 0])) / 100.
    result = []
    for j, gauge in enumerate((*GAUGES, "gap")):
        truth = targets(y)[:, j]
        errors = {model: np.abs(np.rint(100*targets(p)[:, j])-np.rint(100*truth)) / 100.
                  for model, p in predictions.items()}
        bands = [("all", np.isfinite(truth))]
        if j < 2:
            bands += [(k, (truth >= lo) & (truth < hi)) for k, lo, hi in
                      [("<4", -np.inf, 4), ("4..<15", 4, 15), ("15..<25", 15, 25)]]
            bands += [("25..28", (truth >= 25) & (truth <= 28)), (">28", truth > 28)]
        for band, selected in bands:
            if not np.any(selected):
                continue
            for model, e in errors.items():
                a = e[selected]
                strict = (j < 2) & (truth[selected] <= 28)
                hits = np.sum(strict & (a < np.where(truth[selected] < 25, .30, .20)))
                delta = a-errors["S"][selected]
                lo, hi = paired_ci(delta, fam[selected], study.SEED)
                result.append([gauge, band, model, len(a), int(hits) if np.any(strict) else "",
                               int(strict.sum()), *np.round([a.mean(), np.median(a), np.quantile(a, .9),
                                                            a.max(), delta.mean(), lo, hi], 6)])
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("prepared", "scratch", "out"):
        p.add_argument("--"+arg, type=Path, required=True)
    args = p.parse_args()
    if args.scratch.resolve().is_relative_to(V53.parent):
        p.error("저장소 외부의 비공개 scratch 경로가 필요합니다")
    cached = study.cache_path(args.scratch)
    with np.load(args.prepared / "s_inputs.npz", allow_pickle=False) as data:
        d = {k: data[k] for k in ("dev", "fold", "md", "family", "Y", "F", "m", "Z", "hand",
                                  "pop", "sequence")}
    d["Y"][~d["dev"]] = np.nan
    expected = study.read_dev_table()[0]
    if list(d["md"][d["dev"]]) != expected:
        raise ValueError("원본 S와 신뢰도 실험 차분 순서가 다름")
    key = hashlib.sha256(cached.name.encode())
    for file in [Path(__file__), V53/"fingering/fit_s.py", V53/"fingering/search.py",
                 V53/"fingering/training.py", V53/"fingering/select_s.py", V53/"balance/fit_r.py",
                 V53/"tempo/fit_gauge.py", args.prepared/"s_inputs.npz",
                 *[args.prepared/f"s_aux_{outer}.npz" for outer in range(5)]]:
        key.update(file.read_bytes())
    checkpoint = cached / key.hexdigest()
    checkpoint.mkdir(mode=0o700, exist_ok=True)
    pred = {m: np.full((len(d["dev"]), 2), np.nan) for m in ("S", "matched", "composition")}
    counts = []
    for f in range(5):
        test = d["dev"] & (d["fold"] == f)
        dst = checkpoint / f"pred-{f}.npz"
        if not dst.exists():
            with np.load(cached / f"fold-{f}.npz", allow_pickle=False) as src:
                raw = list(zip(*(src[f"col{i}"] for i in range(9))))
            models, report = fit_fold(d, raw, args.prepared, f)
            with tempfile.NamedTemporaryFile(dir=checkpoint, delete=False) as handle:
                np.savez_compressed(handle, **models, report=json.dumps(report))
                tmp = handle.name
            os.replace(tmp, dst)
            print(f"개발 곡군 {f+1}/5 S 및 두 재적합 완료", flush=True)
        with np.load(dst, allow_pickle=False) as src:
            for model in pred:
                pred[model][test] = src[model]
            counts += json.loads(str(src["report"]))
    # S는 해당 분할로 다시 적합한 R을 20% 섞는다. 전 개발자료로 적합한 R 표를 읽으면 누출된다.
    ruler = reference(d, 0)
    rated_easy = np.isfinite(d["Y"][:, 0])
    for a in pred.values():
        a[rated_easy] = .2*ruler + .8*a[rated_easy]
    metrics = evaluate(d, {m: a[d["dev"]] for m, a in pred.items()})
    with (V53 / "fingering/results/controlled.tsv").open() as file:
        archived = next(r for r in csv.DictReader(file, delimiter="\t")
                        if r["model"] == "S" and r["subset"] == "all")
    for gauge in (*GAUGES, "gap"):
        baseline = next(r for r in metrics if r[:3] == [gauge, "all", "S"])
        if abs(baseline[6]-float(archived[gauge+"_mae"])) > .000006:
            raise ValueError("공개 S 개발 검증 기준 불일치")
    args.out.mkdir(parents=True, exist_ok=True)
    for name, rows in [
        ("risk_difference", [["gauge","families","draws","delta_mae_80","family_p025","family_p975"],
                             *risk_difference(cached)]),
        ("chart_fit", [["gauge","band","model","charts","strict_hits","strict_eligible","mae","median",
                       "p90","max","mae_delta_S","family_delta_p025","family_delta_p975"], *metrics]),
        ("chart_support", [["fold","gauge","available_aux","reweighted_aux","mean_factor_reweighted"], *counts]),
    ]:
        with tempfile.NamedTemporaryFile("w", dir=args.out, delete=False) as out:
            csv.writer(out, delimiter="\t", lineterminator="\n").writerows(rows)
            tmp = out.name
        os.replace(tmp, args.out/(name+".tsv"))


if __name__ == "__main__":
    main()
