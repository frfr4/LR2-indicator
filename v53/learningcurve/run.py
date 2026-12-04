"""개발 원곡군만 사용해 고정 v53S의 학습 표본 수와 일반화 오차를 측정한다."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import sys

for env in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[env] = "1"

import numpy as np
import scipy
from scipy.spatial.distance import cdist

HERE = Path(__file__).resolve().parent
S = HERE.parent / "fingering"
sys.path.insert(0, str(S))
from fit_s import MODEL, BLEND
from search import Spec, design, learn, infer, predict
from players_fit import ability, borrowed, joined, official_entries

SEEDS = (530101, 530102, 530103)
DENOMINATORS = (8, 4, 2, 1)
LAMPS = ("easy", "hard", "gap")
FOLDS = range(5)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_development():
    with np.load("s_inputs.npz", allow_pickle=False) as data:
        dev = data["dev"]
        d = {k: data[k][dev] for k in ("md", "Y", "family", "hand", "sequence", "pop", "fold")}
        for key in ("Z", "F"):
            d[key] = data[key][:, dev]
        d["m"] = data["m"]
        d["declared_total"] = data["L"][dev, 34]
    if len(d["md"]) != 2027 or len(np.unique(d["family"])) != 1396:
        raise ValueError("예상한 개발 차분/원곡군 수와 다릅니다.")
    return d


def take_families(d, fold, divisor, seed):
    pool = np.unique(d["family"][d["fold"] != fold])
    rng = np.random.default_rng([seed, fold])
    nested = rng.permutation(pool)[:len(pool) // divisor]
    train = np.isin(d["family"], nested)
    if np.any(train & (d["fold"] == fold)):
        raise ValueError("평가 곡군이 학습에 섞였습니다.")
    return train


def fit_fold(d, design_matrices, obs, refs, train, valid):
    users, items, best = obs
    # 표본을 줄일 때 지력·보조값도 그 표본에 든 원곡군의 기록만으로 재학습한다.
    use = train[items]
    u, i, lamp = users[use], items[use], best[use]
    row = np.flatnonzero(train | valid)
    y = d["Y"].copy()
    y[~train] = np.nan
    raw, prior, distances, centers = [], [], [], []
    prior_spec = Spec("none")
    for j, name in enumerate(LAMPS[:2]):
        anchors = np.isfinite(y[:, j])
        slope = np.array([refs[k]["chartDiscrimination"] if a else 0.
                          for k, a in zip(d["md"], anchors)])
        b = np.array([refs[k]["clearDifficulty"][name] if a else 0.
                      for k, a in zip(d["md"], anchors)])
        passed = lamp >= 2 + 2*j
        skill, counts = ability(u, i, passed, slope, b, anchors)
        aux_target, n, _, slope_hat, information = borrowed(
            d, u, i, passed, train & ~anchors, skill, counts)
        aux = np.column_stack((aux_target, n, information, slope_hat))
        (z, w), (rz, rw) = design_matrices[j]
        cost = d["F"][j]
        model = learn(z, w, cost, j, MODEL, d["pop"], y[:, j], train, d["m"], aux,
                      y[:, 1] if j == 0 else None)
        raw.append(infer(z[row], cost[row], model, MODEL))
        base = learn(rz, rw, cost, j, prior_spec, d["pop"], y[:,j], train, d["m"], aux,
                     y[:,1] if j == 0 else None)
        prior.append(infer(rz[row], cost[row], base, prior_spec))
        # S 커널이 사용하는 가중·표준화 좌표. 보조값 또는 같은 평가곡을 이웃으로 쓰지 않는다.
        mean, scale = model[:2]
        distance = cdist((z[valid] - mean)*scale, (z[anchors] - mean)*scale)
        distances.append(distance.min(axis=1))
        centers.append([anchors.sum(), np.isfinite(aux_target).sum()])
    p = .8 * predict(raw, d["m"], *BLEND) + .2 * predict(prior, d["m"], .65, .5, .5)
    p[d["declared_total"][row] < 50, 0] = -1.
    return dict(row=row, prediction=p,
                distance=np.column_stack(distances), centers=np.array(centers))


def write_tsv(directory, name, rows):
    with (directory / name).open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def scores(y, p):
    truth = np.rint(100*y)
    residual = np.rint(100*p) - truth
    for j, name in enumerate(LAMPS):
        known = np.isfinite(y[:, j]) if j < 2 else np.isfinite(y).all(1)
        err = abs(residual[known, j] if j < 2 else np.diff(residual[known], axis=1)[:, 0])
        result = dict(lamp=name, n=len(err), mae=round(err.mean()/100, 5),
                      median=round(np.median(err)/100, 5), p90=round(np.quantile(err, .9)/100, 5),
                      worst=round(err.max()/100, 5))
        if j < 2:
            reference = truth[known, j]
            result.update(strict=int(np.count_nonzero((err < np.where(reference < 2500, 30, 20)) &
                                                       (reference <= 2800))),
                          eligible=int(np.count_nonzero(reference <= 2800)))
        else:
            result.update(strict="", eligible="")
        yield result


def source_manifest():
    root = HERE.parents[1]
    # 포함한 모듈들의 실제 경로를 기록해 계산 코드가 달라진 중단점을 구분한다.
    modules = list(sys.modules.values())
    paths = {Path(m.__file__).resolve() for m in modules if getattr(m, "__file__", None)
             and Path(m.__file__).suffix == ".py" and Path(m.__file__).resolve().is_relative_to(root)}
    return {str(p.relative_to(root)): digest(p) for p in sorted(paths)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("prepared", type=Path, help="S 입력·공개 기준·BEST가 준비된 비공개 폴더")
    ap.add_argument("cache", type=Path, help="저장소 밖 비공개 중단점 폴더")
    ap.add_argument("output", type=Path, help="집계표를 기록할 폴더")
    args = ap.parse_args()
    prepared, cache, out = (p.resolve() for p in (args.prepared, args.cache, args.output))
    if cache.is_relative_to(HERE.parents[1]):
        ap.error("중단점은 저장소 밖에 둡니다.")
    os.chdir(prepared)
    manifest = dict(inputs={name: digest(Path(name)) for name in ("s_inputs.npz", "observations.zip", "entries.json")},
                    sources=source_manifest(), python=platform.python_version(), numpy=np.__version__,
                    scipy=scipy.__version__, seeds=SEEDS, denominators=DENOMINATORS)
    stamp = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    cache = cache / stamp
    cache.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    d = read_development()
    obs = joined(d)
    refs = official_entries(Path("entries.json"))
    matrices = [(design(d, j, MODEL), design(d, j, Spec("none"))) for j in (0, 1)]
    metrics, inventory, by_distance = [], [], []
    worst = []
    for divisor in DENOMINATORS:
        for seed in SEEDS if divisor > 1 else SEEDS[:1]:
            pred = np.full_like(d["Y"], np.nan)
            nearest = np.full_like(pred, np.nan)
            training_y, training_p = [], []
            for fold in FOLDS:
                train = take_families(d, fold, divisor, seed)
                valid = d["fold"] == fold
                ckpt = cache / f"sample-{divisor}-{seed}-{fold}.npz"
                if not ckpt.exists():
                    record = fit_fold(d, matrices, obs, refs, train, valid)
                    temporary = ckpt.with_suffix(".part")
                    with temporary.open("wb") as fp:
                        np.savez_compressed(fp, **record)
                    temporary.replace(ckpt)
                with np.load(ckpt, allow_pickle=False) as record:
                    row = record["row"]
                    if not np.array_equal(row, np.flatnonzero(train | valid)):
                        raise ValueError("중단점 행 순서 불일치")
                    p = record["prediction"]
                    pred[valid] = p[valid[row]]
                    nearest[valid] = record["distance"]
                    training_y.append(d["Y"][train])
                    training_p.append(p[train[row]])
                    c = record["centers"]
                inventory.append(dict(denominator=divisor, seed=seed, fold=fold,
                                      families=len(np.unique(d["family"][train])), train=int(train.sum()),
                                      validation=int(valid.sum()), easy_anchors=c[0, 0], easy_aux=c[0, 1],
                                      hard_anchors=c[1, 0], hard_aux=c[1, 1]))
                print(f"학습 분율 1/{divisor}, 시드 {seed}, 분할 {fold} 완료", flush=True)
            if not np.isfinite(pred).all() or not np.isfinite(nearest).all():
                raise ValueError("개발 원곡군 외부 예측 누락")
            for name, y, p in (("validation", d["Y"], pred), ("train", np.vstack(training_y), np.vstack(training_p))):
                for r in scores(y, p):
                    metrics.append(dict(denominator=divisor, seed=seed, population=name, **r))
            if divisor == 1:
                for j, lamp in enumerate(LAMPS[:2]):
                    y = d["Y"][:, j]
                    keys = np.flatnonzero(np.isfinite(y))
                    ordered = keys[np.argsort(nearest[keys, j], kind="stable")]
                    for q, part in enumerate(np.array_split(ordered, 4), 1):
                        summary = list(scores(d["Y"][part], pred[part]))[j]
                        by_distance.append(dict(quartile=q, min_distance=round(nearest[part,j].min(), 6),
                                                max_distance=round(nearest[part,j].max(), 6), **summary))
                    error = np.abs(np.rint(100*pred[keys,j]) - np.rint(100*y[keys]))
                    for idx in keys[np.argsort(-error, kind="stable")[:5]]:
                        worst.append(dict(lamp=lamp, md5=d["md"][idx], nearest=round(nearest[idx,j], 6),
                                          reference=round(y[idx], 2), prediction=round(pred[idx,j], 2)))
    with (S / "results/controlled.tsv").open() as f:
        baseline, = (r for r in csv.DictReader(f, delimiter="\t")
                     if r["model"] == "S" and r["subset"] == "all")
    full = [r for r in metrics if r["denominator"] == 1 and r["population"] == "validation"]
    for r in full:
        for k in ("n", "mae", "median", "p90", "strict"):
            if r[k] != "" and float(baseline[r["lamp"]+"_"+k]) != r[k]:
                raise ValueError(f"S 개발 기준 재현 실패 {r['lamp']} {k}")
    for name, rows in (("curve.tsv", metrics), ("folds.tsv", inventory), ("distance.tsv", by_distance),
                       ("worst.tsv", worst)):
        write_tsv(out, name, rows)
    manifest.update(curve_fits=len(inventory), hand_gauge_fits=2*len(inventory), prior_gauge_fits=2*len(inventory), parameter_search=0)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
