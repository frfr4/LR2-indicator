"""Refit neutral gauge representations on sealed development families only.

The deployed S scores are never targets or out-of-fold baseline predictions.
Both S and its R component are reconstructed from the corresponding training
families, using the matching player auxiliary labels. Individual checkpoints
and all row-level predictions stay outside the repository.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, replace
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import time

for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"

import numpy as np
import scipy

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "v53/fingering"))
from fit_s import MODEL, BLEND
from search import Spec, design, learn, infer, predict


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(path)


def dump(path, value):
    atomic(path, (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True,
                            allow_nan=False) + "\n").encode())


def save_npz(path, **arrays):
    buf = io.BytesIO()
    np.savez_compressed(buf, **arrays)
    atomic(path, buf.getvalue())


def load_development(path):
    if Path(path).name != "development.npz":
        raise ValueError("Selection must read the isolated development file")
    with np.load(path, allow_pickle=False) as a:
        d = {key: a[key] for key in a.files}
    assert len(d["md"]) == 2027 and d["dev"].all()
    assert len(set(d["family"])) == 1396
    assert np.array_equal(np.isfinite(d["Y"]).sum(0), [991, 981])
    assert d["X"].shape == (2, 2027, 163)
    return d


def folds(d, repeat):
    if repeat == 0:
        return d["fold"]
    if repeat != 1:
        raise ValueError("Only the two prespecified family splits are allowed")
    return np.array([int(hashlib.sha256(f"T1/{s}".encode()).hexdigest()[:8], 16) % 5
                     for s in d["family"]])


def evaluate(pred, truth, family):
    cent = np.rint(pred * 100) - np.rint(truth * 100)
    errors = np.column_stack((cent, cent[:, 1] - cent[:, 0])) / 100
    result = {}
    for j, name in enumerate(("easy", "hard", "gap")):
        use = np.isfinite(errors[:, j])
        error = errors[use, j]
        absolute = np.abs(error)
        v = dict(n=int(use.sum()), families=len(set(family[use])),
                 mae=float(absolute.mean()), median=float(np.median(absolute)),
                 p90=float(np.quantile(absolute, .90)),
                 p95=float(np.quantile(absolute, .95)),
                 worst=float(absolute.max()), bias=float(error.mean()),
                 rmse=float(np.sqrt(np.mean(error ** 2))))
        if j < 2:
            eligible = truth[use, j] <= 28
            hit = np.abs(cent[use, j]) < np.where(truth[use, j] < 25, 30, 20)
            v.update(strict=int(np.sum(hit & eligible)),
                     strict_eligible=int(eligible.sum()))
        result[name] = v
    result["joint_loss"] = result["easy"]["mae"] + result["hard"]["mae"] + .5 * result["gap"]["mae"]
    paired = np.isfinite(truth).all(1) & (truth <= 28).all(1)
    both = (np.abs(cent) < np.where(truth < 25, 30, 20)).all(1)
    result["both_strict"] = dict(n=int(paired.sum()), hits=int((paired & both).sum()))
    return result


def additional(path, d):
    if path is None:
        return None
    with np.load(path, allow_pickle=False) as a:
        index = {str(key): i for i, key in enumerate(a["md"])}
        if not all(str(key) in index for key in d["md"]):
            raise ValueError("New representation is missing development charts")
        order = np.array([index[str(key)] for key in d["md"]])
        x = [a[name][order] for name in ("easy", "hard")]
    assert all(z.ndim == 2 and len(z) == len(d["md"]) and np.isfinite(z).all() for z in x)
    return x


def designs(d, extra, strength):
    result = []
    for j in (0, 1):
        z = d["X"][j]
        w = d["S_input_weight"][j]
        if extra is not None:
            if not strength > 0:
                raise ValueError("Extra representation needs positive strength")
            z = np.column_stack((z, extra[j]))
            w = np.r_[w, np.full(extra[j].shape[1], strength / np.sqrt(extra[j].shape[1]))]
        result.append((z, w))
    return result


def auxiliary(dataset, repeat, fold, d, group):
    path = dataset / (f"aux_{fold}.npz" if repeat == 0 else f"aux_T1_{fold}.npz")
    with np.load(path, allow_pickle=False) as a:
        assert np.array_equal(a["md"], d["md"])
        data = {key: a[key] for key in ("easy", "hard")}
        if "fold" in a:
            assert np.array_equal(a["fold"], group)
    train = group != fold
    for value in data.values():
        if np.isfinite(value[~train, 0]).any():
            raise ValueError("Auxiliary label leakage from validation families")
    return path, data


def sources():
    return [Path(__file__), HERE / "protocol.json",
            *[REPO / "v53/fingering" / name for name in
              ("search.py", "select_s.py", "fit_s.py", "training.py")],
            REPO / "v53/balance/fit_r.py", REPO / "v53/tempo/fit_gauge.py"]


def fit_fold(d, design_pair, aux, group, fold, spec):
    train, test = group != fold, group == fold
    assert not set(d["family"][train]) & set(d["family"][test])
    y = d["Y"].copy()
    y[~train] = np.nan
    out = []
    fitted = []
    for j, name in enumerate(("easy", "hard")):
        z, w = design_pair[j]
        model = learn(z, w, d["F"][j], j, spec, d["pop"], y[:, j], train,
                      d["m"], aux[name], y[:, 1] if j == 0 else None)
        out.append(infer(z[test], d["F"][j, test], model, spec))
        fitted.append(model)
    return test, out, fitted


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("dataset", type=Path)
    cli.add_argument("private", type=Path)
    cli.add_argument("--name", required=True)
    cli.add_argument("--split", type=int, choices=(0, 1), default=0)
    cli.add_argument("--extra", type=Path)
    cli.add_argument("--strength", type=float, default=0.)
    cli.add_argument("--ridge", type=float, default=MODEL.ridge)
    cli.add_argument("--output", type=Path, default=HERE / "results")
    args = cli.parse_args()
    args.private = args.private.resolve()
    if args.private.is_relative_to(REPO):
        raise ValueError("Model checkpoints and row-level data must stay private")
    args.output.mkdir(parents=True, exist_ok=True)
    os.umask(0o077)
    path = args.dataset / "development.npz"
    d = load_development(path)
    group = folds(d, args.split)
    extra = additional(args.extra, d)
    x = designs(d, extra, args.strength)
    spec = replace(MODEL, ridge=args.ridge)
    signature = dict(model=args.name, repeat=args.split, spec=asdict(spec),
                     strength=args.strength, features=[v[0].shape[1] for v in x],
                     data_sha256=sha(path), extra_sha256=sha(args.extra) if args.extra else None,
                     source_sha256={str(p.relative_to(REPO)): sha(p) for p in sources()},
                     numpy=np.__version__, scipy=scipy.__version__)
    digest = hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()
    root = args.private / digest
    root.mkdir(exist_ok=True, parents=True)
    dump(root / "specification.json", signature)
    predictions = np.full((len(d["md"]), 2), np.nan)
    counts = []
    started = time.monotonic()
    newly_fit = 0
    for fold in range(5):
        aux_path, aux = auxiliary(args.dataset, args.split, fold, d, group)
        cache = root / f"fold_{fold}.npz"
        if not cache.exists():
            # The shared R baseline is identified independently of the candidate.
            r_signature = dict(data=sha(path), auxiliary=sha(aux_path), repeat=args.split,
                               fold=fold, source={str(p.relative_to(REPO)): sha(p) for p in sources()[2:]})
            r_key = hashlib.sha256(json.dumps(r_signature, sort_keys=True).encode()).hexdigest()
            r_path = args.private / "prior_r" / (r_key + ".npz")
            if not r_path.exists():
                r_spec = Spec("none")
                r_x = [design(d, j, r_spec) for j in (0, 1)]
                mask, raw, _ = fit_fold(d, r_x, aux, group, fold, r_spec)
                rp = predict(raw, d["m"], .65, .5, .5)
                save_npz(r_path, pred=rp, mask=mask)
                newly_fit += 2
            with np.load(r_path, allow_pickle=False) as old:
                rp, rmask = old["pred"], old["mask"]
            mask, raw, fitted = fit_fold(d, x, aux, group, fold, spec)
            assert np.array_equal(mask, rmask)
            p = .8 * predict(raw, d["m"], *BLEND) + .2 * rp
            # Preserve the existing impossible-EASY domain marker for TOTAL<50.
            p[d["L"][mask, 34] < 50, 0] = -1.
            if not np.isfinite(p).all():
                raise ValueError("Non-finite candidate prediction")
            arrays = dict(mask=mask, pred=p, auxiliary_sha256=np.array(sha(aux_path)))
            for j, model in enumerate(fitted):
                for key, value in zip(("mean", "scale", "center", "alpha", "cost"), model):
                    arrays[f"{j}_{key}"] = value
            save_npz(cache, **arrays)
            newly_fit += 2
            print(json.dumps(dict(model=args.name, split=args.split, fold=fold,
                                  fit_complete=True, elapsed_s=round(time.monotonic()-started, 2))), flush=True)
        with np.load(cache, allow_pickle=False) as a:
            assert str(a["auxiliary_sha256"]) == sha(aux_path)
            mask, p = a["mask"], a["pred"]
            assert np.array_equal(mask, group == fold)
            predictions[mask] = p
        tr = group != fold
        counts.append(dict(fold=fold, train_charts=int(tr.sum()), test_charts=int(mask.sum()),
                           train_families=len(set(d["family"][tr])),
                           test_families=len(set(d["family"][mask])),
                           reference_targets=np.isfinite(d["Y"][tr]).sum(0).tolist(),
                           auxiliary_targets=[int(np.isfinite(aux[key][tr,0]).sum()) for key in ("easy", "hard")]))
    assert np.isfinite(predictions).all()
    score = evaluate(predictions, d["Y"], d["family"])
    save_npz(root / "oof.npz", md=d["md"], pred=predictions, fold=group)
    result = dict(**signature, digest=digest, metrics=score, folds=counts,
                  candidate_lamp_fits=10, newly_executed_lamp_fits_including_R=newly_fit,
                  frozen_outside_evaluations=0, elapsed_s=time.monotonic()-started,
                  prediction_sha256=sha(root / "oof.npz"), checkpoint_directory=digest)
    dump(root / "result.json", result)
    dump(args.output / f"{args.name}_split{args.split}.json", result)
    print(json.dumps(dict(name=args.name, repeat=args.split, digest=digest, metrics=score,
                          newly_executed_lamp_fits_including_R=newly_fit), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
