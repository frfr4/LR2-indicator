"""Freeze development choices, then evaluate the unchanged family holdout once.

Usage: evaluate.py freeze|evaluate MANIFEST SPLIT FEATURES_NPZ FIT_ROOT PUBLIC
The fit root and every per-chart artifact must remain outside the Git repository.
This program performs no estimator fitting. A completed evaluation is replayed
by verifying and reading its saved results, never by selecting another model.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np

from split import memberships
from train import columns, digest, json_write, load, metrics, predict_export, rank

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
STAGES = ("density", "shape", "local", "hands")
SEMANTIC = STAGES[1:]
TABLES = ("insane", "satellite", "stella")
BANDS = ("low", "middle", "high")
SEED = 20261205
BOOTSTRAP_DRAWS = 1000
PRECISION_REQUIRED = .90
MIN_CONFIDENT_PREDICTIONS = 20
MAX_NPS_RATIO = 1.15


def now():
    return datetime.datetime.now(datetime.UTC).isoformat()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode()


def content_hash(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def immutable_json(path, value):
    path = Path(path)
    if path.exists():
        if read(path) != value:
            raise ValueError("Frozen artifact differs: " + str(path))
    else:
        json_write(path, value)


@contextmanager
def locked(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / "freeze-evaluate.lock").open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError("Another freeze/evaluate process is active") from error
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def input_hashes(a):
    return {"manifest": digest(a.manifest), "split": digest(a.split),
            "features": digest(a.features)}


def code_hashes():
    return {name: digest(HERE / (name + ".py")) for name in ("train", "split", "evaluate")}


def verify_probability(p, n):
    p = np.asarray(p, dtype=float)
    if p.shape != (n,) or not np.isfinite(p).all() or np.any((p < 0.) | (p > 1.)):
        raise ValueError("Invalid saved probability vector")
    return p


def align_prediction(saved_ids, prediction, expected):
    ids = [str(x) for x in saved_ids]
    expected = [str(x) for x in expected]
    if len(ids) != len(set(ids)) or set(ids) != set(expected):
        raise ValueError("Development prediction IDs do not match the frozen split")
    p = verify_probability(prediction, len(ids))
    lookup = {md: i for i, md in enumerate(ids)}
    return np.array([p[lookup[md]] for md in expected])


def verify_portable_select(model, select, saved_prediction, stage):
    predicted = verify_probability(predict_export(model,
        [dict(zip(select["names"], row)) for row in select["x"]]), len(select["y"]))
    saved = verify_probability(saved_prediction, len(select["y"]))
    error = float(np.max(np.abs(predicted - saved)))
    if error > 2.e-12:
        raise ValueError("Portable model differs from its saved select predictions: " + stage
                         + " (maximum error=" + repr(error) + ")")
    return error


def counts(data):
    return dict(charts=len(data["y"]), families=len(set(data["family"])),
                source_charts={"DELAY_source": int(np.sum(data["y"] == 0)),
                               "NOTES_source": int(np.sum(data["y"] == 1))})


def family_weights(family):
    totals = Counter(str(f) for f in family)
    return np.array([1. / totals[str(f)] for f in family])


def confidence_stats(data, probability, margin):
    p = verify_probability(probability, len(data["y"]))
    hard = p >= .5
    chosen = np.abs(p - .5) >= margin - 1.e-12
    w = family_weights(data["family"])
    classes = {}
    for label, name in ((0, "DELAY_source"), (1, "NOTES_source")):
        use = chosen & (hard == label)
        correct = data["y"][use] == label
        classes[name] = dict(predicted_charts=int(use.sum()),
                             predicted_families=len(set(data["family"][use])),
                             correct_charts=int(correct.sum()),
                             chart_precision=float(np.mean(correct)) if len(correct) else None,
                             family_weighted_precision=float(np.average(correct, weights=w[use])) if len(correct) else None)
    eligible = all(v["predicted_charts"] >= MIN_CONFIDENT_PREDICTIONS
                   and v["family_weighted_precision"] is not None
                   and v["family_weighted_precision"] >= PRECISION_REQUIRED - 1.e-12
                   for v in classes.values())
    return dict(margin=margin, accepted_charts=int(chosen.sum()),
                accepted_families=len(set(data["family"][chosen])),
                chart_coverage=float(chosen.mean()) if len(chosen) else 0.,
                family_weighted_coverage=float(np.average(chosen, weights=w)) if len(chosen) else 0.,
                by_prediction=classes, meets_development_rule=eligible)


def choose_confidence(train, select, oof, selected):
    trials = []
    for step in range(10):
        margin = step / 20.
        a = confidence_stats(train, oof, margin)
        b = confidence_stats(select, selected, margin)
        trials.append(dict(margin=margin, oof=a, select=b,
                           eligible=a["meets_development_rule"] and b["meets_development_rule"]))
    passing = [x for x in trials if x["eligible"]]
    return dict(status="enabled" if passing else "deferred_no_development_margin",
                margin=passing[0]["margin"] if passing else None,
                minimum_predicted_charts_per_class=MIN_CONFIDENT_PREDICTIONS,
                minimum_family_weighted_precision_per_class=PRECISION_REQUIRED,
                rule="Minimum margin on 0,.05,...,.45 satisfying both predicted classes separately in both OOF and select; never retuned on confirm",
                scope="Confidence in specialist-registration contrast, not human main-axis certainty",
                trials=trials)


def frozen_public(frozen):
    return dict(schema="notesroles-freeze-public-v1", frozen_id=frozen["frozen_id"],
                created_utc=frozen["created_utc"], selected_stage=frozen["selected_stage"],
                selection_rule=frozen["selection_rule"],
                sources=frozen["sources"], code_hashes_at_freeze=frozen["code_hashes"],
                stages={s: {k: frozen["models"][s][k] for k in
                            ("version", "selected_id", "model_sha256", "selected_report_sha256",
                             "development_predictions_sha256", "portable_select_max_error",
                             "development", "development_rank")}
                        for s in STAGES},
                confidence=frozen["confidence"], evaluation_protocol=frozen["evaluation_protocol"],
                development_counts=frozen["development_counts"],
                actual_fits=0, protected_confirm_evaluations=0,
                semantics="Development-only frozen specialist-registration contrast; density is a comparison baseline, not an eligible final semantic model")


def check_frozen(a):
    frozen = read(a.fit_root / "frozen.json")
    payload = {k: v for k, v in frozen.items() if k != "frozen_id"}
    if content_hash(payload) != frozen["frozen_id"]:
        raise ValueError("Frozen model bundle checksum changed")
    if input_hashes(a) != frozen["sources"]:
        raise ValueError("Corpus, family split, or features changed after model freeze")
    current_code = code_hashes()
    for component in ("train", "split"):
        if current_code[component] != frozen["code_hashes"][component]:
            raise ValueError(component + " implementation changed after freeze")
    for stage in STAGES:
        model = frozen["models"][stage]
        for name, expected in model["artifact_hashes"].items():
            if digest(model["artifact_paths"][name]) != expected:
                raise ValueError("Development artifact changed after freeze: " + stage + "/" + name)
    return frozen


def freeze(a):
    frozen_path = a.fit_root / "frozen.json"
    if frozen_path.exists():
        frozen = check_frozen(a)
        immutable_json(a.public / "freeze.json", frozen_public(frozen))
        immutable_json(a.public / "model.json", frozen["models"][frozen["selected_stage"]]["model"])
        return dict(mode="freeze", reused=True, frozen_id=frozen["frozen_id"],
                    selected_stage=frozen["selected_stage"], actual_fits=0, protected_confirm_evaluations=0)
    if (a.fit_root / "evaluation").exists():
        raise ValueError("Evaluation artifacts exist without the original freeze; refusing reselection")
    sources = input_hashes(a)
    train = load(a.manifest, a.split, a.features, ("train",))
    select = load(a.manifest, a.split, a.features, ("select",))
    if set(train["family"]) & set(select["family"]):
        raise ValueError("Development family overlap")
    if set(train["y"]) != {0, 1} or set(select["y"]) != {0, 1}:
        raise ValueError("Both source classes are required in each development partition")
    models, development_predictions = {}, {}
    code = code_hashes()
    for stage in STAGES:
        pointer = a.fit_root / (stage + "-current.json")
        current = read(pointer)
        directory = Path(current["directory"]).resolve()
        if not directory.is_relative_to(a.fit_root.resolve()):
            raise ValueError("Model directory must be inside the private fit root")
        report_path, model_path = directory / "selected.json", directory / "model.json"
        report, model = read(report_path), read(model_path)
        if report["stage"] != stage or report["version"] != current["version"] or report["selected_id"] != current["selected_id"]:
            raise ValueError("Selected model pointer differs from its report")
        for name, value in sources.items():
            if report["source_hashes"][name] != value:
                raise ValueError("A stage was fitted on different inputs: " + stage)
        if report["source_hashes"]["train_code"] != code["train"]:
            raise ValueError("Training code changed since stage fitting")
        if report.get("protected_confirm_evaluations") != 0:
            raise ValueError("A development model has already used the confirm partition")
        allowed = {train["names"][i] for i in columns(train["names"], stage)}
        if not model["features"] or not set(model["features"]) <= allowed:
            raise ValueError("Exported stage contains an excluded input: " + stage)
        pred_path = directory / ("predictions-" + str(report["selected_id"]) + ".npz")
        with np.load(pred_path, allow_pickle=False) as saved:
            oof = align_prediction(saved["train_ids"], saved["oof"], train["ids"])
            selected = align_prediction(saved["select_ids"], saved["select"], select["ids"])
        # Match the artifact being frozen to the development predictions used
        # for selection. Matching report metrics alone would not detect a stale
        # or accidentally replaced model.json with the same feature schema.
        portable_select_error = verify_portable_select(model, select, selected, stage)
        for part, data, p in (("oof", train, oof), ("select", select, selected)):
            reproduced = metrics(data["y"], data["family"], p)
            for key in ("balanced_accuracy", "log_loss", "auc"):
                if abs(reproduced[key] - report["selected"][part][key]) > 1.e-10:
                    raise ValueError("Saved development metric cannot be reproduced: " + stage + "/" + part)
        paths = {"pointer": str(pointer.resolve()), "report": str(report_path),
                 "model": str(model_path), "predictions": str(pred_path)}
        hashes = {k: digest(v) for k, v in paths.items()}
        models[stage] = dict(version=report["version"], selected_id=report["selected_id"],
                             model_sha256=hashes["model"], selected_report_sha256=hashes["report"],
                             development_predictions_sha256=hashes["predictions"],
                             development=report["selected"], development_rank=list(rank(report["selected"])),
                             portable_select_max_error=portable_select_error,
                             artifact_paths=paths, artifact_hashes=hashes, model=model)
        development_predictions[stage] = (oof, selected)
    chosen = max(SEMANTIC, key=lambda s: (tuple(models[s]["development_rank"]), -SEMANTIC.index(s)))
    oof, selected = development_predictions[chosen]
    confidence = choose_confidence(train, select, oof, selected)
    payload = dict(schema="notesroles-freeze-v1", created_utc=now(), sources=sources,
                   code_hashes=code, models=models, selected_stage=chosen,
                   selection_rule="Highest train.rank on OOF and select among shape/local/hands; ties prefer shape, then local, then hands; density is comparison only",
                   confidence=confidence, development_counts={"train": counts(train), "select": counts(select)},
                   evaluation_protocol=dict(bootstrap_draws=BOOTSTRAP_DRAWS, bootstrap_seed=SEED,
                       bootstrap_unit="original-song family with replacement; repeated draws retain multiplicity",
                       matched_nps_max_ratio=MAX_NPS_RATIO,
                       matched_rule="Greedy nearest relative key-NPS difference within identical table and low/middle/high band, using every original-song family at most once globally",
                       final_stage_fixed_before_confirm=True, historical_novelty="unknown; current-training family holdout only"))
    frozen = dict(payload, frozen_id=content_hash(payload))
    immutable_json(frozen_path, frozen)
    immutable_json(a.public / "freeze.json", frozen_public(frozen))
    immutable_json(a.public / "model.json", models[chosen]["model"])
    return dict(mode="freeze", reused=False, frozen_id=frozen["frozen_id"], selected_stage=chosen,
                confidence_status=confidence["status"], confidence_margin=confidence["margin"],
                actual_fits=0, protected_confirm_evaluations=0)


def subset(data, use):
    indices = np.flatnonzero(use)
    return {"y": data["y"][indices], "family": data["family"][indices],
            "metadata": [data["metadata"][i] for i in indices]}


def safe_metrics(data, probability):
    y, family = data["y"], data["family"]
    p = verify_probability(probability, len(y))
    if len(set(y)) == 2:
        return dict(metrics(y, family, p), both_source_classes=True)
    result = dict(counts(data), balanced_accuracy=None, auc=None, log_loss=None,
                  both_source_classes=False, by_source={},
                  semantics="No balanced discrimination estimate without both registered source classes")
    if len(y):
        w = family_weights(family)
        label = int(y[0])
        q = np.clip(p, np.finfo(float).eps, 1. - np.finfo(float).eps)
        result["log_loss"] = float(np.average(-(y * np.log(q) + (1 - y) * np.log1p(-q)), weights=w))
        name = "NOTES_source" if label else "DELAY_source"
        result["by_source"][name] = dict(charts=len(y),
            family_weighted_recall=float(np.average((p >= .5) == label, weights=w)))
    return result


def strata_metrics(data, probability):
    result = {}
    for table in TABLES:
        table_mask = np.array([any(m["table"] == table for m in memberships(r)) for r in data["metadata"]], dtype=bool)
        result[table] = {"all": safe_metrics(subset(data, table_mask), probability[table_mask]), "bands": {}}
        for band in BANDS:
            use = np.array([any(m["table"] == table and m["band"] == band for m in memberships(r)) for r in data["metadata"]], dtype=bool)
            result[table]["bands"][band] = safe_metrics(subset(data, use), probability[use])
    return result


def bootstrap(data, prediction, draws, seed):
    groups = defaultdict(list)
    for i, family in enumerate(data["family"]):
        groups[str(family)].append(i)
    ordered = [np.array(groups[k], dtype=int) for k in sorted(groups)]
    generator = np.random.default_rng(seed)
    observed = defaultdict(list)
    skipped = 0
    for _ in range(draws):
        sample = generator.integers(0, len(ordered), len(ordered))
        indices = np.concatenate([ordered[i] for i in sample])
        # A family drawn twice must contribute twice. Reusing its original ID
        # would make train.metrics downweight the two draws back to one family.
        resampled_family = np.concatenate([np.repeat(str(j), len(ordered[i])) for j, i in enumerate(sample)])
        y = data["y"][indices]
        if len(set(y)) != 2:
            skipped += 1
            continue
        value = metrics(y, resampled_family, prediction[indices])
        for name in ("balanced_accuracy", "auc", "log_loss"):
            observed[name].append(value[name])
        for name in ("DELAY_source", "NOTES_source"):
            observed[name + "_recall"].append(value["by_source"][name]["family_weighted_recall"])
    return dict(method="percentile original-song family bootstrap", seed=seed, requested_draws=draws,
                valid_draws=draws - skipped, skipped_single_class_draws=skipped, confidence_level=.95,
                families=len(ordered), actual_fits=0,
                intervals={name: {"lower": float(np.quantile(values, .025)), "upper": float(np.quantile(values, .975))}
                           for name, values in observed.items()},
                limitation="Sampling uncertainty conditional on this frozen curated-source corpus; does not measure human-label validity or historical novelty")


def nps_pairs(data, predictions, names, matrix, maximum_ratio):
    try:
        nps = matrix[:, names.index("density.key_nps")]
    except ValueError as error:
        raise ValueError("Mean key NPS required for the predeclared matching audit") from error
    if not np.isfinite(nps).all() or np.any(nps < 0.):
        raise ValueError("Invalid key NPS")
    cells = defaultdict(lambda: {0: [], 1: []})
    for i, row in enumerate(data["metadata"]):
        if nps[i] <= 0.:
            continue
        for m in memberships(row):
            if m["table"] in TABLES and m["band"] in BANDS:
                cells[(m["table"], m["band"])][int(data["y"][i])].append(i)
    edges = []
    for (table, band), classes in cells.items():
        for n in classes[1]:
            for d in classes[0]:
                if data["family"][n] == data["family"][d]:
                    continue
                ratio = float(max(nps[n], nps[d]) / min(nps[n], nps[d]))
                if ratio <= maximum_ratio + 1.e-12:
                    edges.append((ratio - 1., table, band, str(data["ids"][n]), str(data["ids"][d]), n, d))
    used, pairs = set(), []
    for relative, table, band, _, _, n, d in sorted(edges):
        nf, df = str(data["family"][n]), str(data["family"][d])
        if nf in used or df in used:
            continue
        used.update((nf, df))
        pairs.append(dict(table=table, band=band, notes_index=n, delay_index=d,
                          notes_md5=str(data["ids"][n]), delay_md5=str(data["ids"][d]),
                          notes_family=nf, delay_family=df, notes_key_nps=float(nps[n]), delay_key_nps=float(nps[d]),
                          relative_difference=relative))
    public = dict(pairs=len(pairs), independent_families=len(used),
                  eligible_edges=len(edges), max_allowed_ratio=maximum_ratio,
                  matching="Greedy nearest relative NPS difference; original-song families used once across all table/band strata",
                  by_table_band=dict(Counter(p["table"] + ":" + p["band"] for p in pairs)), models={},
                  limitation="Density-matched held-out registration contrast, not a causal or independent human-label experiment")
    if pairs:
        ni = np.array([p["notes_index"] for p in pairs])
        di = np.array([p["delay_index"] for p in pairs])
        all_idx = np.concatenate((ni, di))
        paired_data = {"y": data["y"][all_idx], "family": data["family"][all_idx]}
        public["largest_observed_relative_difference"] = max(p["relative_difference"] for p in pairs)
        for stage, probability in predictions.items():
            difference = probability[ni] - probability[di]
            public["models"][stage] = dict(notes_ranked_above_delay=int(np.sum(difference > 0.)),
                ties=int(np.sum(difference == 0.)), notes_ranked_below_delay=int(np.sum(difference < 0.)),
                pair_ranking_accuracy=float(np.mean((difference > 0.) + .5 * (difference == 0.))),
                mean_probability_difference=float(np.mean(difference)),
                chart_metrics=safe_metrics(paired_data, probability[all_idx]))
    return public, pairs


def atomic_npz(path, **arrays):
    path = Path(path)
    tmp = path.with_suffix(".tmp")
    with tmp.open("wb") as out:
        np.savez_compressed(out, **arrays)
    os.replace(tmp, path)


def cached_prediction(path, data, frozen, stage):
    with np.load(path, allow_pickle=False) as saved:
        if str(saved["frozen_id"].item()) != frozen["frozen_id"] or str(saved["stage"].item()) != stage:
            raise ValueError("Prediction cache belongs to a different frozen evaluation")
        if not np.array_equal(saved["ids"], data["ids"]) or not np.array_equal(saved["family"], data["family"]) or not np.array_equal(saved["target"], data["y"]):
            raise ValueError("Prediction cache differs from the protected family split")
        return verify_probability(saved["probability"], len(data["y"]))


def completed_result(a, frozen, state_path, state):
    report_path = state_path.parent / "report.json"
    if not report_path.exists():
        return None
    report = read(report_path)
    if report["frozen_id"] != frozen["frozen_id"]:
        raise ValueError("Saved confirmation result belongs to another freeze")
    if state.get("report_sha256") and digest(report_path) != state["report_sha256"]:
        raise ValueError("Saved confirmation report changed")
    if state.get("public_report_sha256") and (not (a.public / "confirm.json").exists()
            or digest(a.public / "confirm.json") != state["public_report_sha256"]):
        raise ValueError("Published confirmation report is missing or changed")
    for stage in STAGES:
        record = state["models"][stage]
        if record.get("status") != "completed" or digest(record["path"]) != record["sha256"]:
            raise ValueError("Saved confirmation prediction changed: " + stage)
    if state.get("pairs_sha256") and digest(state_path.parent / "nps-pairs.json") != state["pairs_sha256"]:
        raise ValueError("Private matching audit changed")
    if state.get("status") != "completed":
        immutable_json(a.public / "confirm.json", report)
        state.update(status="completed", report_sha256=digest(report_path),
                     public_report_sha256=digest(a.public / "confirm.json"),
                     pairs_sha256=digest(state_path.parent / "nps-pairs.json"))
        json_write(state_path, state)
    return dict(mode="evaluate", reused=True, frozen_id=frozen["frozen_id"],
                selected_stage=frozen["selected_stage"], confirm=report["confirm"],
                actual_fits=0, new_confirm_evaluations=0,
                logical_confirm_evaluations_per_model=1)


def evaluate(a):
    frozen = check_frozen(a)
    immutable_json(a.public / "freeze.json", frozen_public(frozen))
    immutable_json(a.public / "model.json", frozen["models"][frozen["selected_stage"]]["model"])
    directory = a.fit_root / "evaluation"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    state_path = directory / "state.json"
    if state_path.exists():
        state = read(state_path)
        if state["frozen_id"] != frozen["frozen_id"]:
            raise ValueError("Confirm has already been opened for a different model freeze")
        if state["frozen_file_sha256"] != digest(a.fit_root / "frozen.json"):
            raise ValueError("Frozen file changed after confirmation was opened")
        completed = completed_result(a, frozen, state_path, state)
        if completed is not None:
            return completed
        if state.get("status") == "completed":
            raise ValueError("Completed confirmation report is missing; refusing reevaluation")
    else:
        if (a.public / "confirm.json").exists():
            raise ValueError("A public confirmation result already exists without its private ledger")
        state = dict(schema="notesroles-confirm-state-v1", frozen_id=frozen["frozen_id"],
                     frozen_file_sha256=digest(a.fit_root / "frozen.json"),
                     opened_utc=now(), status="started", models={}, execution_attempts=[])
    state["execution_attempts"].append(dict(started_utc=now(), code_sha256=digest(__file__), status="started"))
    attempt = len(state["execution_attempts"]) - 1
    json_write(state_path, state)
    try:
        data = load(a.manifest, a.split, a.features, ("confirm",))
        if set(data["y"]) != {0, 1}:
            raise ValueError("Protected confirmation requires both registered source classes")
        if len(data["ids"]) != len(set(data["ids"])):
            raise ValueError("Duplicate chart in confirmation")
        # Only now, after immutable model selection, inspect the protected split.
        split = read(a.split)
        development_families = {r["family"] for r in split["rows"] if r["role"] in ("train", "select")}
        if set(data["family"]) & development_families:
            raise ValueError("Protected family overlaps development data")
        vectors = [dict(zip(data["names"], row)) for row in data["x"]]
        predictions = {}
        new_predictions = 0
        for stage in STAGES:
            path = directory / (stage + "-predictions.npz")
            record = state["models"].setdefault(stage, {"status": "not_started", "prediction_attempts": 0})
            if path.exists():
                if record.get("sha256") and digest(path) != record["sha256"]:
                    raise ValueError("Confirmation prediction cache changed: " + stage)
                probability = cached_prediction(path, data, frozen, stage)
            else:
                if record["status"] == "completed":
                    raise ValueError("Completed prediction artifact is missing: " + stage)
                record.update(status="started", prediction_attempts=record["prediction_attempts"] + 1)
                json_write(state_path, state)
                probability = verify_probability(predict_export(frozen["models"][stage]["model"], vectors), len(data["y"]))
                atomic_npz(path, ids=data["ids"], family=data["family"], target=data["y"], probability=probability,
                           frozen_id=np.array(frozen["frozen_id"]), stage=np.array(stage))
                new_predictions += 1
            record.update(status="completed", path=str(path), sha256=digest(path))
            json_write(state_path, state)
            predictions[stage] = probability
        final_stage = frozen["selected_stage"]
        results = {stage: dict(overall=safe_metrics(data, probability), tables=strata_metrics(data, probability),
                              model_sha256=frozen["models"][stage]["model_sha256"],
                              logical_confirm_evaluations=1,
                              prediction_attempts=state["models"][stage]["prediction_attempts"])
                   for stage, probability in predictions.items()}
        config = frozen["evaluation_protocol"]
        interval = bootstrap(data, predictions[final_stage], config["bootstrap_draws"], config["bootstrap_seed"])
        paired, private_pairs = nps_pairs(data, predictions, data["names"], data["x"], config["matched_nps_max_ratio"])
        immutable_json(directory / "nps-pairs.json", dict(frozen_id=frozen["frozen_id"], pairs=private_pairs))
        margin = frozen["confidence"]["margin"]
        confidence = dict(status=frozen["confidence"]["status"], margin=margin,
                          selection_scope="OOF and select only; unchanged after seeing confirm")
        if margin is not None:
            confidence["confirm"] = confidence_stats(data, predictions[final_stage], margin)
            confidence["confirm"].pop("meets_development_rule")
        report = dict(schema="notesroles-confirm-public-v1", frozen_id=frozen["frozen_id"],
                      selected_stage=final_stage, selected_before_confirm=True, sources=frozen["sources"],
                      evaluation_code_sha256=digest(__file__),
                      evaluation_code_changed_since_freeze=digest(__file__) != frozen["code_hashes"]["evaluate"],
                      confirm=counts(data), family_overlap_with_development=0,
                      scope="Current-training held-out original-song families; historical training exposure is unknown; not a new external-source population",
                      models=results, final_model_family_bootstrap=interval,
                      confidence=confidence, density_matched_pairs=paired,
                      actual_fits=0, logical_confirm_evaluations_per_model=1,
                      logical_model_confirm_evaluations=len(STAGES),
                      execution_attempts=len(state["execution_attempts"]),
                      s_baseline_status="not included in this evaluator; native S cache audit is separate",
                      interpretation="Specialist-registration contrast only. No whole-song exclusive primary-axis or human movement accuracy is established.")
        immutable_json(directory / "report.json", report)
        immutable_json(a.public / "confirm.json", report)
        state["execution_attempts"][attempt]["status"] = "completed"
        state.update(status="completed", report_sha256=digest(directory / "report.json"),
                     public_report_sha256=digest(a.public / "confirm.json"),
                     pairs_sha256=digest(directory / "nps-pairs.json"))
        json_write(state_path, state)
        return dict(mode="evaluate", reused=False, frozen_id=frozen["frozen_id"], selected_stage=final_stage,
                    confirm=report["confirm"], actual_fits=0, new_confirm_prediction_vectors=new_predictions,
                    logical_confirm_evaluations_per_model=1,
                    selected_metrics=results[final_stage]["overall"])
    except BaseException as error:
        state["execution_attempts"][attempt].update(status="failed_or_interrupted", error=type(error).__name__ + ": " + str(error))
        json_write(state_path, state)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "evaluate"))
    parser.add_argument("manifest", type=Path)
    parser.add_argument("split", type=Path)
    parser.add_argument("features", type=Path)
    parser.add_argument("fit_root", type=Path)
    parser.add_argument("public", type=Path)
    a = parser.parse_args()
    os.umask(0o077)
    a.fit_root, a.public = a.fit_root.resolve(), a.public.resolve()
    if a.fit_root.is_relative_to(REPO):
        raise ValueError("Per-chart evaluation artifacts must remain outside Git")
    with locked(a.fit_root):
        result = freeze(a) if a.mode == "freeze" else evaluate(a)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
