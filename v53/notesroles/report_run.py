"""Publish completed-fit counts and frozen-model diagnostics, without new fits.

Per-chart weak targets, predictions, and native phrase records remain private.
The original S score comparison is a ranking diagnostic, not calibration.
"""
from __future__ import annotations
import argparse
from collections import Counter
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3

import numpy as np
from evaluate import content_hash, safe_metrics, strata_metrics
from features import PHRASE_ARGS
from train import digest, json_write, load, predict_export

ROOT = Path(__file__).resolve().parents[2]
STAGES = ("density", "shape", "local", "hands")
QUALIA = "3544024ea5deff997deb4ce2ce5dbfc2"


def read(path):
    return json.loads(Path(path).read_text())


def ledger(private, public, frozen):
    rows, stages = [], {}
    configurations = set()
    for stage in STAGES:
        artifact = frozen["models"][stage]
        paths = artifact["artifact_paths"]
        for key, path in paths.items():
            if digest(path) != artifact["artifact_hashes"][key]:
                raise ValueError("Frozen artifact changed: " + stage + ":" + key)
        report = read(paths["report"])
        configs = {r["id"]: r["config"] for r in report["candidates"]}
        dbpath = Path(paths["report"]).parent / "fits.sqlite"
        # Read-only SQLite connection: reporting cannot add or rewrite fits.
        with sqlite3.connect("file:" + str(dbpath) + "?mode=ro", uri=True) as db:
            executed = db.execute("select attempt,config,partition,status,train_families,train_rows,elapsed_s from fits order by attempt").fetchall()
        status = Counter(r[3] for r in executed)
        if status["completed"] != report["actual_fits"]:
            raise ValueError("Completed fit ledger disagrees with report")
        distinct = set()
        for attempt, cid, partition, state, families, charts, elapsed in executed:
            config = json.dumps(configs[cid], sort_keys=True, separators=(",", ":"))
            configurations.add(config)
            if state == "completed":
                distinct.add((cid, partition))
            rows.append(dict(stage=stage, version=report["version"], attempt=attempt,
                             setting=cid, training_subset=partition, status=state,
                             train_families=families, train_charts=charts,
                             elapsed_seconds=elapsed, config=config))
        stages[stage] = dict(settings=len(configs), input_features=report["feature_count"],
                             selected_portable_features=len(artifact["model"]["features"]),
                             actual_fits=status["completed"], attempts_by_status=dict(status),
                             distinct_setting_subset_fits=len(distinct),
                             full_training_fits=sum(r[2] == "all_train" and r[3] == "completed" for r in executed),
                             selected_id=artifact["selected_id"], selected_config=configs[artifact["selected_id"]],
                             ledger_sha256=digest(dbpath), model_sha256=artifact["model_sha256"])
    public.mkdir(parents=True, exist_ok=True)
    table = public / "fit-ledger.tsv"
    with table.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)
    counts = Counter(r["status"] for r in rows)
    summary = dict(schema="notesroles-completed-fit-ledger-v1", frozen_id=frozen["frozen_id"],
                   stages=stages, stages_count=len(STAGES), hyperparameter_specifications=len(configurations),
                   stage_setting_specifications=sum(s["settings"] for s in stages.values()),
                   actual_completed_fits=counts["completed"], attempts_by_status=dict(counts),
                   actual_full_training_fits=sum(s["full_training_fits"] for s in stages.values()),
                   actual_cross_validation_fits=sum(r["status"] == "completed" and r["training_subset"] != "all_train" for r in rows),
                   axes_fitted=0, outputs_fitted=["binary specialist-registration contrast"],
                   bootstrap_fits=0, model_control_fits=0, reporting_fits=0,
                   settings_table_sha256=digest(table), reporting_code_sha256=digest(__file__),
                   note="Each estimator.fit is one actual fit; internal boosting trees, reused predictions, bootstrap draws and layouts are not additional fits.")
    json_write(public / "fit-ledger.json", summary)
    return summary


def without_loss(value):
    if isinstance(value, dict):
        return {k: without_loss(v) for k, v in value.items() if k != "log_loss"}
    return value


def native_chart(private, public, md5):
    provenance = read(public / "features-provenance.json")
    recipe = hashlib.sha256(json.dumps(PHRASE_ARGS).encode()).hexdigest()[:12]
    path = private / "features/native" / (provenance["extractor_sha256"] + "-" + recipe) / (md5 + ".jsonl.gz")
    receipt = read(private / "features/cache-ledger.json")[md5]
    if digest(path) != receipt["cache_sha256"]:
        raise ValueError("Native input cache changed: " + md5)
    charts = [r for line in gzip.decompress(path.read_bytes()).splitlines()
              if (r := json.loads(line))["type"] == "chart"]
    if len(charts) != 1:
        raise ValueError("One native chart summary is required")
    if charts[0].get("md5") != md5 or charts[0].get("id") != md5 or charts[0].get("rate") != 1 or charts[0].get("decode_seed") != 0:
        raise ValueError("Native chart identity or clock changed")
    return charts[0]


def frozen_diagnostics(private, public, frozen):
    state = read(private / "fits/evaluation/state.json")
    if state["status"] != "completed" or state["frozen_id"] != frozen["frozen_id"]:
        raise ValueError("Complete the frozen confirm evaluation before this diagnostic")
    if digest(private / "fits/frozen.json") != state["frozen_file_sha256"]:
        raise ValueError("Frozen bundle changed after confirmation")
    if digest(private / "fits/evaluation/report.json") != state["report_sha256"]:
        raise ValueError("Confirm report changed")
    sources = (private / "manifest.json", private / "split.json", private / "features/features.npz")
    confirm = load(*sources, ("confirm",))
    native = [native_chart(private, public, str(md5)) for md5 in confirm["ids"]]
    scores = np.array([r["native"]["s"] for r in native])
    if not all(r["native"]["axes"][:3] == ["NOTES", "TECH", "DELAY"] for r in native):
        raise ValueError("S axes changed")
    total = scores[:, 0] + scores[:, 2]
    ratio = np.divide(scores[:, 0], total, out=np.full(len(total), .5), where=total > 0.)
    baseline = dict(overall=without_loss(safe_metrics(confirm, ratio)),
                    tables=without_loss(strata_metrics(confirm, ratio)),
                    ties=int(np.sum(scores[:, 0] == scores[:, 2])),
                    zero_sum=int(np.sum(total == 0.)),
                    decision="NOTES >= DELAY; ties assigned to the NOTES side",
                    ranking="NOTES / (NOTES + DELAY); original displayed S scores, no fitted threshold",
                    probability_calibration=False, actual_fits=0,
                    interpretation="Radar-axis ranking against weak registration contrasts; not a human main-axis correctness score.")
    pair_path = private / "fits/evaluation/nps-pairs.json"
    pair_document = read(pair_path)
    if digest(pair_path) != state["pairs_sha256"] or pair_document["frozen_id"] != frozen["frozen_id"]:
        raise ValueError("Frozen NPS pair record changed")
    pairs = pair_document["pairs"]
    used = set()
    for pair in pairs:
        for label, side in ((1, "notes"), (0, "delay")):
            j = pair[side + "_index"]
            if not 0 <= j < len(confirm["ids"]) or str(confirm["ids"][j]) != pair[side + "_md5"] or str(confirm["family"][j]) != pair[side + "_family"] or confirm["y"][j] != label:
                raise ValueError("NPS pair does not match frozen confirm rows")
            if pair[side + "_family"] in used:
                raise ValueError("NPS pairing reused an original-song family")
            used.add(pair[side + "_family"])
    if pairs:
        ni = np.array([p["notes_index"] for p in pairs])
        di = np.array([p["delay_index"] for p in pairs])
        idx = np.concatenate((ni, di))
        diff = ratio[ni] - ratio[di]
        baseline["density_matched"] = dict(pairs=len(pairs), rank_wins=int(np.sum(diff > 0.)),
                                           rank_ties=int(np.sum(diff == 0.)),
                                           rank_rate=float(np.mean((diff > 0.) + .5 * (diff == 0.))),
                                           metrics=without_loss(safe_metrics(dict(y=confirm["y"][idx], family=confirm["family"][idx]), ratio[idx])))
    # The known diagnostic partition was excluded from training/selection.
    diagnostic = load(*sources, ("diagnostic",))
    vectors = [dict(zip(diagnostic["names"], row)) for row in diagnostic["x"]]
    prediction = {s: predict_export(frozen["models"][s]["model"], vectors) for s in STAGES}
    private_out = private / "postfreeze-diagnostics"
    private_out.mkdir(mode=0o700, exist_ok=True)
    np.savez_compressed(private_out / "diagnostic-predictions.npz", ids=diagnostic["ids"],
                        family=diagnostic["family"], **prediction)
    mixed = np.array([len(set(r["labels"])) > 1 for r in diagnostic["metadata"]])
    mixed_report = dict(charts=int(mixed.sum()), families=len(set(diagnostic["family"][mixed])),
                        classification_accuracy=None, models={})
    for stage, values in prediction.items():
        p = values[mixed]
        mixed_report["models"][stage] = dict(quantiles={str(q): float(np.quantile(p, q)) for q in (0., .25, .5, .75, 1.)},
                                             delay_side=int(np.sum(p < .5)), notes_side=int(np.sum(p >= .5)))
    mixed_report["interpretation"] = "Both source registrations are positive evidence; binary preference cannot establish that either role is absent or equally difficult."
    qualia_idx = np.flatnonzero(diagnostic["ids"] == QUALIA)
    if len(qualia_idx) != 1:
        raise ValueError("Qualia must remain a single known diagnostic")
    i = int(qualia_idx[0])
    q = native_chart(private, public, QUALIA)
    fields = ("width1_fraction", "width2_fraction", "width3plus_fraction", "js21_pair_fraction", "hs31_pair_fraction",
              "double_disjoint_pair_fraction", "double_uniform_triple_fraction",
              "double_translation_pair_fraction", "same_width_move_run_max")
    qualia = dict(md5=QUALIA, known_diagnostic=True, excluded_from_development_and_confirm=True,
                  source_registration_predictions={s: float(v[i]) for s, v in prediction.items()},
                  s_axes=q["native"]["axes"], s_scores=q["native"]["s"], counts=q["counts"],
                  original_motion={k: q["role"][k] for k in fields if k in q["role"]},
                  interpretation="Predictions are chart-level source contrasts. They neither replace NOTES/DELAY scores nor establish a per-phrase human role label.")
    report = dict(schema="notesroles-postfreeze-diagnostics-v1", frozen_id=frozen["frozen_id"],
                  selected_stage=frozen["selected_stage"], s_baseline=baseline,
                  mixed_sources=mixed_report, qualia=qualia,
                  actual_fits=0, confirm_model_predictions_recomputed=0,
                  known_diagnostic_prediction_vectors_this_execution=len(STAGES),
                  private_diagnostic_predictions_sha256=digest(private_out / "diagnostic-predictions.npz"),
                  code_sha256=digest(__file__))
    json_write(public / "postfreeze-diagnostics.json", report)
    return report


def source_structure(private, public, frozen):
    """Describe development-source overlap without inventing phrase targets."""
    sources = (private / "manifest.json", private / "split.json", private / "features/features.npz")
    fields = ["global.motion." + key for key in
              ("width1_fraction", "width2_fraction", "width3plus_fraction", "js21_pair_fraction",
               "hs31_pair_fraction", "double_disjoint_pair_fraction", "double_uniform_triple_fraction",
               "consecutive_rehit4_head_fraction")]
    result = {}
    for role in ("train", "select"):
        data = load(*sources, (role,))
        result[role] = {}
        for label, name in ((0, "DELAY_source"), (1, "NOTES_source")):
            use = data["y"] == label
            # Chart distribution is descriptive only; fitting/evaluation use
            # family weights elsewhere. State the unit instead of mixing them.
            result[role][name] = dict(charts=int(use.sum()), families=len(set(data["family"][use])),
                                      chart_quantiles={field: {str(q): float(np.quantile(data["x"][use, data["names"].index(field)], q))
                                                              for q in (0., .25, .5, .75, 1.)} for field in fields})
    report = dict(schema="notesroles-source-structure-v1", frozen_id=frozen["frozen_id"],
                  splits=result, distribution_unit="chart (descriptive, not independent-family inference)",
                  interpretation="Native structural occurrences overlap across source registrations. A width transition is not by itself a full JS/HS or dominant-axis label.",
                  actual_fits=0, confirm_data_used=False, code_sha256=digest(__file__))
    json_write(public / "source-structure.json", report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("public", type=Path)
    a = parser.parse_args()
    if a.private.resolve().is_relative_to(ROOT):
        raise ValueError("Private input and diagnostic records cannot be stored in public Git")
    frozen = read(a.private / "fits/frozen.json")
    if content_hash({k: v for k, v in frozen.items() if k != "frozen_id"}) != frozen["frozen_id"]:
        raise ValueError("Frozen model payload checksum changed")
    for name, path in (("manifest", a.private / "manifest.json"), ("split", a.private / "split.json"),
                       ("features", a.private / "features/features.npz")):
        if digest(path) != frozen["sources"][name]:
            raise ValueError("Frozen input changed: " + name)
    run = ledger(a.private, a.public, frozen)
    diag = frozen_diagnostics(a.private, a.public, frozen)
    source_structure(a.private, a.public, frozen)
    print(json.dumps(dict(actual_completed_fits=run["actual_completed_fits"],
                          cross_validation_fits=run["actual_cross_validation_fits"],
                          full_training_fits=run["actual_full_training_fits"],
                          s_baseline=diag["s_baseline"]["overall"],
                          qualia=diag["qualia"]["source_registration_predictions"],
                          new_fits=0), ensure_ascii=False))


if __name__ == "__main__":
    main()
