"""Fit chart-level registration contrasts with original-song group validation.

The target is partial public specialist-table evidence. No phrase inherits a
whole-chart label, and no difficulty/radar score is fitted by this program.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import hashlib
import itertools
import json
import os
from pathlib import Path
import sqlite3
import time

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, log_loss, roc_auc_score
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier
from threadpoolctl import threadpool_limits
from split import memberships

ROOT = Path(__file__).resolve().parents[2]
SEED = 20261205


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def json_write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    os.replace(tmp, path)


def weights(y, family, balanced=True):
    counts = Counter(family)
    w = np.array([1. / counts[f] for f in family])
    if balanced:
        for label in np.unique(y):
            use = y == label
            w[use] /= w[use].sum()
    return w * len(w) / w.sum()


def metrics(y, family, probability):
    w = weights(y, family)
    hard = probability >= .5
    rates = {}
    for label, name in ((0, "DELAY_source"), (1, "NOTES_source")):
        use = y == label
        rates[name] = dict(charts=int(use.sum()), correct=int(np.sum(hard[use] == label)),
                           family_weighted_recall=float(np.average(hard[use] == label, weights=w[use])) if np.any(use) else None)
    return dict(charts=len(y), families=len(set(family)),
                balanced_accuracy=float(balanced_accuracy_score(y, hard, sample_weight=w)),
                log_loss=float(log_loss(y, probability, labels=[0, 1], sample_weight=w)),
                auc=float(roc_auc_score(y, probability, sample_weight=w)) if len(set(y)) == 2 else None,
                by_source=rates,
                semantics="registration-contrast discrimination, not exclusive human main-axis accuracy")


def columns(names, stage):
    # Musical BPM notation may be doubled while the actual movement is exactly
    # the same. Beat-grid fields are descriptive only, never role predictors.
    def semantic(name):
        if ".beat_gap_" in name or ".scratch_" in name or ".ln_head_fraction" in name:
            return False
        # These two measurements describe four fingers only after a concrete
        # hand/device projection. On a whole seven-key mask they have no valid
        # hand interpretation and introduce an arbitrary left-side preference.
        if ".motion.finger_neighbour_switch_mean" in name or ".motion.finger_inside_switch_mean" in name:
            return False
        return True
    usable = [i for i, n in enumerate(names) if semantic(n)]
    if stage == "density":
        return [i for i, n in enumerate(names) if n in ("density.key_nps", "density.local_key_nps_q90", "density.local_key_nps_max")]
    if stage == "shape":
        return [i for i in usable if names[i].startswith("global.motion.")]
    if stage == "local":
        return [i for i in usable if names[i].startswith(("global.motion.", "local.motion."))]
    if stage == "hands":
        return [i for i in usable if not names[i].startswith("density.")]
    raise ValueError(stage)


def choices(stage):
    # Every setting is independently fitted on five training folds and all
    # development families. Reweighting a fixed prediction is not a fit.
    for c in (.003, .01, .03, .1, .3, 1., 3., 10.):
        yield dict(kind="logistic", C=c)
    for depth, leaf in itertools.product((2, 3, 4, 5), (5, 15, 30)):
        yield dict(kind="tree", max_depth=depth, min_samples_leaf=leaf)
    for leaves, regularization in itertools.product((3, 7, 15), (.1, 1., 10.)):
        yield dict(kind="hist", max_leaf_nodes=leaves, l2_regularization=regularization,
                   learning_rate=.07, max_iter=120, min_samples_leaf=15)


def fit(cfg, x, y, family):
    # Constant-column removal and scaling see training rows only.
    keep = np.flatnonzero(np.std(x, axis=0) > 1.e-12)
    if not len(keep):
        raise ValueError("No variable training feature")
    z = x[:, keep]
    scaler = StandardScaler().fit(z)
    z = scaler.transform(z)
    params = {k: v for k, v in cfg.items() if k != "kind"}
    if cfg["kind"] == "logistic":
        estimator = LogisticRegression(**params, solver="lbfgs", max_iter=1600, tol=1.e-7, random_state=SEED)
    elif cfg["kind"] == "tree":
        estimator = DecisionTreeClassifier(**params, random_state=SEED)
    elif cfg["kind"] == "hist":
        estimator = HistGradientBoostingClassifier(**params, early_stopping=False, random_state=SEED)
    else:
        raise ValueError(cfg)
    with threadpool_limits(limits=1):
        estimator.fit(z, y, sample_weight=weights(y, family))
    return dict(keep=keep, scaler=scaler, estimator=estimator, config=cfg)


def predict(model, x):
    z = model["scaler"].transform(x[:, model["keep"]])
    with threadpool_limits(limits=1):
        return model["estimator"].predict_proba(z)[:, 1]


def logged_fit(db, config_id, partition, cfg, x, y, family):
    started = time.monotonic()
    with db:
        cursor = db.execute("insert into fits(config,partition,status,train_families,train_rows,elapsed_s,error) values(?,?,?,?,?,?,?)",
                            (config_id, partition, "started", len(set(family)), len(y), 0., ""))
        attempt = cursor.lastrowid
    try:
        model = fit(cfg, x, y, family)
    except Exception as error:
        with db:
            db.execute("update fits set status=?,elapsed_s=?,error=? where attempt=?",
                       ("failed", time.monotonic() - started, str(error), attempt))
        raise
    with db:
        db.execute("update fits set status=?,elapsed_s=? where attempt=?",
                   ("completed", time.monotonic() - started, attempt))
    return model


def load(manifest_path, split_path, feature_path, roles):
    if not set(roles) <= {"train", "select", "confirm", "diagnostic"}:
        raise ValueError("Unknown role")
    manifest = json.loads(Path(manifest_path).read_text())
    split = json.loads(Path(split_path).read_text())
    if split["manifest_sha256"] != digest(manifest_path):
        raise ValueError("Manifest changed after the split was frozen")
    meta = {r["md5"]: r for r in manifest["charts"]}
    d = np.load(feature_path, allow_pickle=False)
    at = {str(m): i for i, m in enumerate(d["ids"])}
    rows = [r for r in split["rows"] if r["role"] in roles]
    idx = np.array([at[r["md5"]] for r in rows])
    return dict(ids=np.array([r["md5"] for r in rows]),
                family=np.array([r["family"] for r in rows]),
                y=np.array([-1 if r["target"] is None else r["target"] for r in rows]),
                fold=np.array([r["fold"] for r in rows]),
                x=d["x"][idx], names=[str(n) for n in d["names"]],
                metadata=[meta[r["md5"]] for r in rows])


def table_metrics(data, prediction):
    result = {}
    for table in ("insane", "satellite", "stella"):
        use = np.array([any(m["table"] == table for m in memberships(r)) for r in data["metadata"]])
        if use.sum() and len(set(data["y"][use])) == 2:
            result[table] = metrics(data["y"][use], data["family"][use], prediction[use])
    return result


def rank(result):
    a, b = result["oof"], result["select"]
    return (min(a["balanced_accuracy"], b["balanced_accuracy"]),
            .5 * (a["balanced_accuracy"] + b["balanced_accuracy"]),
            -.5 * (a["log_loss"] + b["log_loss"]))


def export(model, selected_names):
    estimator = model["estimator"]
    result = dict(schema="notesroles-classifier-v1", config=model["config"],
                  semantics="P(NOTES-source-only | NOTES-source-only or DELAY-source-only), under balanced partial-label sampling; not a radar score",
                  features=[selected_names[i] for i in model["keep"]],
                  mean=model["scaler"].mean_.tolist(), scale=model["scaler"].scale_.tolist(),
                  protected_inputs=["title", "difficulty", "S_scores", "Qualia identity", "global_pressure"])
    if isinstance(estimator, LogisticRegression):
        result.update(kind="logistic", coefficient=estimator.coef_[0].tolist(), intercept=float(estimator.intercept_[0]))
    elif isinstance(estimator, DecisionTreeClassifier):
        tree = estimator.tree_
        result.update(kind="tree", children_left=tree.children_left.tolist(), children_right=tree.children_right.tolist(),
                      feature=tree.feature.tolist(), threshold=tree.threshold.tolist(),
                      positive=[float(v[0, 1] / v[0].sum()) for v in tree.value])
    else:
        trees = []
        for row in estimator._predictors:
            assert len(row) == 1
            nodes = row[0].nodes
            trees.append({key: nodes[key].tolist() for key in
                          ("value", "feature_idx", "num_threshold", "left", "right", "is_leaf", "missing_go_to_left")})
        result.update(kind="hist", intercept=float(estimator._baseline_prediction.ravel()[0]), trees=trees)
    return result


def predict_export(model, vectors):
    x = np.array([[r[n] for n in model["features"]] for r in vectors], dtype=float)
    z = (x - np.array(model["mean"])) / np.array(model["scale"])
    if model["kind"] == "logistic":
        raw = z @ np.array(model["coefficient"]) + model["intercept"]
    elif model["kind"] == "tree":
        out = []
        for row in z:
            node = 0
            while model["children_left"][node] >= 0:
                node = model["children_left"][node] if row[model["feature"][node]] <= model["threshold"][node] else model["children_right"][node]
            out.append(model["positive"][node])
        return np.array(out)
    else:
        raw = np.full(len(z), model["intercept"])
        for tree in model["trees"]:
            for i, row in enumerate(z):
                node = 0
                while not tree["is_leaf"][node]:
                    node = tree["left"][node] if row[tree["feature_idx"][node]] <= tree["num_threshold"][node] else tree["right"][node]
                raw[i] += tree["value"][node]
    # Probability boundedness is not a cap on any difficulty or radar output.
    from scipy.special import expit
    return expit(raw)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("split", type=Path)
    p.add_argument("features", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--stage", choices=("density", "shape", "local", "hands"), required=True)
    p.add_argument("--public", type=Path, required=True)
    a = p.parse_args()
    if a.out.resolve().is_relative_to(ROOT):
        raise ValueError("Fit ledgers and per-chart targets must remain private")
    train = load(a.manifest, a.split, a.features, ("train",))
    select = load(a.manifest, a.split, a.features, ("select",))
    assert not set(train["family"]) & set(select["family"])
    cols = columns(train["names"], a.stage)
    if not cols:
        raise ValueError("Empty feature stage")
    selected_names = [train["names"][i] for i in cols]
    x, xs = train["x"][:, cols], select["x"][:, cols]
    y, families = train["y"], train["family"]
    sources = {"manifest": digest(a.manifest), "split": digest(a.split), "features": digest(a.features), "train_code": digest(__file__)}
    version = hashlib.sha256(json.dumps(dict(stage=a.stage, sources=sources), sort_keys=True).encode()).hexdigest()
    dest = a.out / a.stage / version
    dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    configs = list(choices(a.stage))
    new_fits = 0
    started = time.monotonic()
    with sqlite3.connect(dest / "fits.sqlite") as db:
        db.execute("create table if not exists runs (id integer primary key, result text not null)")
        db.execute("create table if not exists fits (attempt integer primary key autoincrement, config integer, partition text, status text, train_families integer, train_rows integer, elapsed_s real, error text)")
        results = {i: json.loads(r) for i, r in db.execute("select id,result from runs")}
        for i, cfg in enumerate(configs):
            if i in results:
                continue
            pred = np.full(len(y), np.nan)
            for fold in sorted(set(train["fold"])):
                tr, te = train["fold"] != fold, train["fold"] == fold
                assert not set(families[tr]) & set(families[te])
                model = logged_fit(db, i, f"fold{fold}", cfg, x[tr], y[tr], families[tr])
                pred[te] = predict(model, x[te])
                new_fits += 1
            assert np.isfinite(pred).all()
            model = logged_fit(db, i, "all_train", cfg, x, y, families)
            select_pred = predict(model, xs)
            joblib.dump(model, dest / f"model-{i}.joblib")
            new_fits += 1
            result = dict(id=i, config=cfg, oof=metrics(y, families, pred),
                          select=metrics(select["y"], select["family"], select_pred),
                          oof_tables=table_metrics(train, pred), select_tables=table_metrics(select, select_pred))
            np.savez_compressed(dest / f"predictions-{i}.npz", train_ids=train["ids"], oof=pred,
                                select_ids=select["ids"], select=select_pred)
            with db:
                db.execute("insert into runs values(?,?)", (i, json.dumps(result)))
            results[i] = result
            print(json.dumps(dict(stage=a.stage, setting=i + 1, settings=len(configs),
                                  fits=new_fits, oof=round(result['oof']['balanced_accuracy'], 4),
                                  select=round(result['select']['balanced_accuracy'], 4))), flush=True)
        best = max(results, key=lambda i: (rank(results[i]), -i))
        total_fits = db.execute("select count(*) from fits where status='completed'").fetchone()[0]
        distinct_fits = db.execute("select count(*) from (select config,partition from fits where status='completed' group by config,partition)").fetchone()[0]
        attempt_status = dict(db.execute("select status,count(*) from fits group by status"))
        full_fits = db.execute("select count(*) from fits where status='completed' and partition='all_train'").fetchone()[0]
    model = joblib.load(dest / f"model-{best}.joblib")
    serialized = export(model, selected_names)
    vectors = [dict(zip(selected_names, row)) for row in np.concatenate((x, xs))]
    error = float(np.max(np.abs(predict_export(serialized, vectors) - predict(model, np.concatenate((x, xs))))))
    if error > 2.e-12:
        raise ValueError(f"Portable model disagrees with fitted model: {error}")
    report = dict(stage=a.stage, version=version, settings=len(configs),
                  actual_fits=total_fits, new_fits_this_execution=new_fits,
                  distinct_config_training_subset_fits=distinct_fits,
                  fit_attempts_by_status=attempt_status,
                  folds=5, actual_full_train_fits=full_fits,
                  distinct_full_train_settings=len(configs), feature_count=len(cols),
                  train_charts=len(y), train_families=len(set(families)),
                  select_charts=len(select["y"]), select_families=len(set(select["family"])),
                  protected_confirm_evaluations=0, selected_id=best, selected=results[best],
                  source_hashes=sources, family_overlap=0, export_max_error=error,
                  elapsed_s=time.monotonic() - started,
                  conclusions_limited_to="public specialist registration contrasts; no main-axis ground truth or difficulty fitting",
                  candidates=[results[i] for i in sorted(results)])
    json_write(dest / "selected.json", report)
    json_write(dest / "model.json", serialized)
    json_write(a.out / (a.stage + "-current.json"), dict(directory=str(dest), version=version, selected_id=best))
    json_write(a.public / (a.stage + "-training.json"), report)
    json_write(a.public / (a.stage + "-model.json"), serialized)
    print(json.dumps(dict(stage=a.stage, selected_id=best, actual_fits=total_fits,
                          new_fits=new_fits, selected=results[best], export_max_error=error)))


if __name__ == "__main__":
    main()
