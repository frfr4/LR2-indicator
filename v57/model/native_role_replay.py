"""Evaluate saved R5 full/held-fold coefficients on available original BMS inputs.

No network access, fitting, label changes or silent denominator reduction.
Actual-only coverage and the fixed-population archive fallback are separate.
"""
from __future__ import annotations
import argparse
from collections import Counter
import datetime
import json
from pathlib import Path
import numpy as np
from data import load, sha
from balance_qp import predict
from balance_run import core_role, core_specialist
from metrics import AXES, SIX, TARGETS, PRESERVED, EPS, groups, row_state, spread


def save_once(path, value):
    if path.exists():
        raise ValueError("Refusing to overwrite a precision-validation snapshot")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n")


def main(args):
    private, repo = args.private.resolve(), args.repo.resolve()
    d = load(private, args.metadata)
    features = json.loads((private / "balance-inputs.json").read_text())["features14"]
    rd = private / "rounds/R5"
    fit_paths = {str(fold): rd / ("fit-" + str(fold) + ".json") for fold in list(range(5)) + ["full"]}
    fits = {fold: json.loads(path.read_text()) for fold, path in fit_paths.items()}
    beta = np.array(fits["full"]["coefficients"])
    selected = json.loads((repo / "v57/runtime/selection.json").read_text())
    if selected["model_checkpoint_sha256"] != sha(fit_paths["full"]):
        raise ValueError("Different runtime model")
    required = {r["md5"] for r in d["historical_rows"] + d["specialist_rows"]}
    if len(required) != 144:
        raise ValueError("Fixed historical regression denominator changed")
    paths = sorted(args.cache.glob("*.json"))
    if len(paths) != args.expected_cache_count:
        raise ValueError("Cache inventory changed; choose a new explicit snapshot")
    cache, manifest = {}, []
    for path in paths:
        if path.stem not in required:
            continue
        raw = path.read_bytes()
        record = json.loads(raw)
        if record["id"] != path.stem:
            raise ValueError("Native cache identity differs")
        cache[record["id"]] = record
        manifest.append({"id": record["id"], "cache_file": str(path.resolve()),
                         "cache_sha256": sha(path), "original_sha256": record["original_sha256"],
                         "binary_sha256": record["binary_sha256"], "features8": record["features8"],
                         "native_source_score8": record["score8"]})
    if len(cache) != len(manifest):
        raise ValueError("Duplicate native cache identity")
    get_archive = lambda rows: np.array([features[r["md5"]][:8] for r in rows])
    get_x = lambda rows: np.array([cache[r["md5"]]["features8"] if r["md5"] in cache else features[r["md5"]][:8] for r in rows])
    get_mask = lambda rows: np.array([r["md5"] in cache for r in rows])
    current_x = get_x(d["rows"])
    current, current_raw = predict(d["base"], current_x, beta)
    oof = d["base"].copy()
    oof_raw = np.zeros((91, 3))
    for fold in range(5):
        held = np.array([r["fold"] == fold for r in d["rows"]])
        fold_beta = np.array(fits[str(fold)]["coefficients"])
        oof[held], oof_raw[held] = predict(d["base"][held], current_x[held], fold_beta)
    historical, historical_raw = predict(d["historical_base"], get_x(d["historical_rows"]), beta)
    specialist, specialist_raw = predict(d["specialist_base"], get_x(d["specialist_rows"]), beta)
    coverage, native_results, mixed_results, precision = {}, {}, {}, {}
    protected_mismatches = {}
    collections = (
        ("current91", d["rows"], d["base"], current, current_raw),
        ("OOF91", d["rows"], d["base"], oof, oof_raw),
        ("expanded97", d["historical_rows"], d["historical_base"], historical, historical_raw),
        ("specialists47", d["specialist_rows"], d["specialist_base"], specialist, specialist_raw),
    )
    for key, rows, baseline, score, raw in collections:
        mask = get_mask(rows)
        available = [r for r, yes in zip(rows, mask) if yes]
        missing = [r for r, yes in zip(rows, mask) if not yes]
        if not mask.any():
            raise ValueError("No actual originals in fixed cohort")
        catalogue = set(d["catalogue_ids"])
        coverage[key] = {"fixed_denominator": len(rows), "actual_original_available": len(available),
                         "archive_only_missing": len(missing),
                         "missing_inside_2640": sum(r["md5"] in catalogue for r in missing),
                         "missing_outside_2640": sum(r["md5"] not in catalogue for r in missing)}
        if key != "specialists47":
            coverage[key]["actual_primary_memberships"] = dict(Counter(a for r in available for a in r["primary"]))
            native_results[key] = core_role(baseline[mask], score[mask], available, groups(available, d["metadata"]))
            mixed_results[key] = core_role(baseline, score, rows, groups(rows, d["metadata"]))
        else:
            native_results[key] = core_specialist(baseline[mask], score[mask])
            native_results[key]["charts"] = len(available)
            mixed_results[key] = core_specialist(baseline, score)
        native_scores = np.array([cache[r["md5"]]["score8"] for r in available])
        protected_mismatches[key] = {AXES[j]: int(np.count_nonzero(native_scores[:, j] != baseline[mask, j])) for j in PRESERVED}
        if any(protected_mismatches[key].values()):
            raise ValueError("Native preserved coordinates differ from fixed role baseline")
        if key == "OOF91":
            archive_score = baseline.copy()
            archive_raw = np.zeros((len(rows), 3))
            for fold in range(5):
                held = np.array([r["fold"] == fold for r in rows])
                archive_score[held], archive_raw[held] = predict(baseline[held], get_archive(rows)[held], np.array(fits[str(fold)]["coefficients"]))
        else:
            archive_score, archive_raw = predict(baseline, get_archive(rows), beta)
        precision[key] = {AXES[j]: {
            "actual_vs_archive_display_delta": spread(score[mask, j] - archive_score[mask, j]),
            "actual_vs_archive_raw_delta": spread(raw[mask, k] - archive_raw[mask, k]),
            "changed_display_rows": int(np.count_nonzero(score[mask, j] != archive_score[mask, j])),
        } for k, j in enumerate(TARGETS)}
    state = row_state(d["base"], d["rows"])
    directions = []
    for i, row in enumerate(d["rows"]):
        if state["hit"][i]:
            continue
        winner = SIX[int(d["base"][i, SIX].argmax())]
        if winner not in TARGETS:
            continue
        declared = [AXES.index(a) for a in row["primary"]]
        before = float(d["base"][i, winner] - max(d["base"][i, j] for j in declared))
        after = float(current[i, winner] - max(current[i, j] for j in declared))
        directions.append({"overstated_axis": AXES[winner], "actual_original_available": row["md5"] in cache,
                           "baseline_margin": before, "candidate_margin": after,
                           "improved": after < before - EPS, "corrected": after < 0.})
    if len(directions) != 2:
        raise ValueError("Directional case denominator changed")
    native_input = {
        "schema": "v57-private-native-role-replay-input-1", "snapshot": args.snapshot,
        "native_cache_inventory_count": len(paths), "records": manifest,
        "missing_fixed_historical144_ids": sorted(required - cache.keys()),
        "model_sha256": {fold: sha(path) for fold, path in fit_paths.items()},
        "private_fixed_inputs_sha256": sha(private / "inputs.json"),
        "private_secondary_inputs_sha256": sha(private / "secondary-inputs.json"),
        "private_balance_inputs_sha256": sha(private / "balance-inputs.json"),
        "uses_no_new_labels_or_model_fits": True,
    }
    private_folder = rd / args.snapshot
    input_path = private_folder / "inputs.json"
    predictions_path = private_folder / "predictions.json"
    save_once(input_path, native_input)
    save_once(predictions_path, {"current91": current.tolist(), "current91_raw": current_raw.tolist(),
        "OOF91": oof.tolist(), "OOF91_raw": oof_raw.tolist(),
        "expanded97": historical.tolist(), "expanded97_raw": historical_raw.tolist(),
        "specialists47": specialist.tolist(), "specialists47_raw": specialist_raw.tolist(),
        "actual_mask_current91": get_mask(d["rows"]).tolist(),
        "actual_mask_expanded97": get_mask(d["historical_rows"]).tolist(),
        "actual_mask_specialists47": get_mask(d["specialist_rows"]).tolist()})
    report = {
        "schema": "v57-selected-native-original-role-replay-1", "snapshot": args.snapshot,
        "generated_utc": datetime.datetime.now(datetime.UTC).isoformat(),
        "native_cache_inventory_count_at_snapshot": len(paths),
        "historical144_actual_available": len(cache), "historical144_missing": len(required - cache.keys()),
        "coverage": coverage, "actual_originals_only": native_results,
        "fixed_full_populations_with_explicit_archive_fallback": mixed_results,
        "actual_source_precision_effect_at_same_saved_coefficients": precision,
        "native_five_preserved_axis_mismatch_counts": protected_mismatches,
        "directional_cases": directions,
        "available_original_core_gates_passed": all(r["passed"] for r in native_results.values()),
        "mixed_fallback_full_regression_passed": all(r["passed"] for r in mixed_results.values()),
        "whole_144_original_validation_complete": len(cache) == 144,
        "whole_2640_original_validation_claimed": False,
        "OOF_uses_each_actual_held_chart_features_and_its_saved_fold_coefficients": True,
        "missing_rows_removed_from_fixed_full_regression": 0,
        "new_model_fits": 0, "new_labels": 0, "network_requests": 0,
        "native_BMS_decode_performed_by_this_script": False,
        "native_decode_binary_sha256": sorted({r["binary_sha256"] for r in cache.values()}),
        "model_sha256": native_input["model_sha256"], "private_snapshot_inputs_sha256": sha(input_path),
        "private_snapshot_predictions_sha256": sha(predictions_path),
        "script_sha256": sha(Path(__file__)),
        "limitations": ["Unobtained originals retain archive-clock evaluation and are not counted as exact-original validation.",
                        "Previously exposed human role labels remain unchanged; this is replay rather than a new held-out study."],
    }
    output = repo / "v57/model/rounds/R5" / (args.snapshot + ".json")
    save_once(output, report)
    print(json.dumps({"snapshot": args.snapshot, "historical144_actual_available": len(cache),
        "historical144_missing": len(required - cache.keys()),
        "actual_original_core_passed": report["available_original_core_gates_passed"],
        "mixed_fallback_full_passed": report["mixed_fallback_full_regression_passed"],
        "directional_cases": directions}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("metadata", type=Path)
    parser.add_argument("repo", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("snapshot")
    parser.add_argument("expected_cache_count", type=int)
    main(parser.parse_args())
