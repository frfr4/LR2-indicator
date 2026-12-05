"""Replay the selected R5 checkpoints without running an optimizer.

The frozen training source, input cohort and model files remain unchanged.
Only aggregate equality and feasibility evidence is written publicly.
"""
from __future__ import annotations
import argparse
from collections import Counter
import datetime
import json
from pathlib import Path
import re
import numpy as np
from data import load, sha
from balance_qp import prior, predict, SCORE_UNIT
from balance_reduce import prepare, PRIOR_MULTIPLIER
from metrics import EPS, PRESERVED


def difference(left, right):
    a, b = np.asarray(left), np.asarray(right)
    if a.shape != b.shape:
        raise ValueError("Replayed array shape changed")
    return float(np.max(np.abs(a - b))) if a.size else 0.


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main(args):
    private = args.private.resolve()
    repo = args.repo.resolve()
    rd = private / "rounds/R5"
    public = repo / "v57/model/rounds/R5"
    lock_path = public / "lock.json"
    lock = json.loads(lock_path.read_text())
    lock_sha = sha(lock_path)
    require(sha(rd / "lock.json") == lock_sha, "Public/private lock differs")
    frozen_time = datetime.datetime.fromisoformat(lock["frozen_utc"])
    for name, digest in lock["source_sha256"].items():
        require(sha(rd / "source" / name) == digest, "Snapshot source differs")
        require(sha(Path(__file__).parent / name) == digest, "Live replay import differs from frozen source")
    for name, digest in lock["private_inputs_sha256"].items():
        require(sha(private / name) == digest, "Frozen input differs")
    for path, key in ((repo / "v57/balance-protocol.md", "balance_protocol_sha256"),
                      (repo / "v57/balance-scope.json", "balance_scope_sha256"),
                      (repo / "v57/motion/source-validation.json", "source_repair_validation_sha256"),
                      (repo / "v57/model/balance-input-manifest.json", "balance_input_manifest_sha256"),
                      (repo / lock["audit_file"], "audit_sha256")):
        require(sha(path) == lock[key], "Frozen protocol/input/source audit differs")
    d = load(private, args.metadata)
    inputs = json.loads((private / "balance-inputs.json").read_text())
    features = inputs["features14"]
    get_x = lambda rows: np.array([features[r["md5"]][:8] for r in rows])
    x = get_x(d["rows"])
    saved = json.loads((rd / "predictions.json").read_text())
    results = json.loads((public / "results.json").read_text())
    require(sha(rd / "predictions.json") == results["private_predictions_sha256"], "Prediction checkpoint differs")
    oof = d["base"].copy()
    array_errors = Counter()
    summaries = []
    coefficients = []
    for fold in list(range(5)) + ["full"]:
        path = rd / ("fit-" + str(fold) + ".json")
        fit = json.loads(path.read_text())
        lp = json.loads((rd / ("LP-" + str(fold) + ".json")).read_text())
        require(sha(path) == results["fit_checkpoint_sha256"][str(fold)], "Saved fit differs")
        require(fit["round_lock_sha256"] == lp["round_lock_sha256"] == lock_sha, "Checkpoint lock differs")
        require(fit["executed_source_sha256"] == lock["source_sha256"], "Executed source differs")
        use = np.array([fold == "full" or r["fold"] != fold for r in d["rows"]])
        train_rows = [r for r, yes in zip(d["rows"], use) if yes]
        held_rows = [r for r, yes in zip(d["rows"], ~use) if yes]
        require(not ({r["family"] for r in train_rows} & {r["family"] for r in held_rows}), "Family leakage")
        require(fit["training_ids"] == [r["md5"] for r in train_rows], "Training membership differs")
        require(fit["training_families"] == sorted({r["family"] for r in train_rows}), "Training families differ")
        require(fit["training_primary_counts"] == dict(Counter(a for r in train_rows for a in r["primary"])), "Training role counts differ")
        m = prepare(train_rows, x[use], d["base"][use])
        hard, soft = m["hard_indices"], m["soft_indices"]
        pairs = {
            "rms": m["rms"], "prior": prior(8),
            "function_prior_gram": m["gram"],
            "function_prior_gram_eigenvalues": m["gram_eigenvalues"],
            "hard_matrix": m["A"][hard], "hard_bound": m["b"][hard],
            "soft_matrix": m["A"][soft], "soft_bound": m["b"][soft],
            "soft_weights": m["soft_weights"],
        }
        for name, value in pairs.items():
            error = difference(value, fit[name])
            array_errors[name] = max(array_errors[name], error)
            require(error == 0., "Saved training quantity differs: " + name)
        exact = {
            "training_pivots": m["pivots"],
            "hard_records": [m["constraint_records"][j] for j in hard],
            "soft_records": [m["constraint_records"][j] for j in soft],
            "constant_relations": m["constant_relations"],
            "constant_failed_relations": sum(not r["satisfied"] for r in m["constant_relations"]),
            "active_error_charts": m["active_chart_count"],
            "active_error_families": m["active_family_count"],
            "numerical_rank": m["numerical_rank"], "rank_tolerance": m["rank_tolerance"],
            "parameter_tiebreak": m["tiebreak"], "score_unit": SCORE_UNIT,
            "prior_multiplier": PRIOR_MULTIPLIER,
        }
        for name, value in exact.items():
            require(value == fit[name], "Saved training selection differs: " + name)
        start = datetime.datetime.fromisoformat(fit["started_utc"])
        end = datetime.datetime.fromisoformat(fit["completed_utc"])
        lp_start = datetime.datetime.fromisoformat(lp["started_utc"])
        lp_end = datetime.datetime.fromisoformat(lp["completed_utc"])
        require(frozen_time <= lp_start <= lp_end <= start <= end, "Execution predates lock or time order changed")
        require(lp["success"] and not lp["warmstart_supplied_to_QP"], "Wrong LP evidence")
        beta = np.array(fit["coefficients"])
        require(np.isfinite(beta).all() and beta.min() >= 0., "Invalid coefficient")
        above = float(max(0., np.max(beta - prior(8))))
        require(above <= 1.e-12, "Coefficient prior bound violated")
        theta = beta * m["rms"] / SCORE_UNIT
        primal = float(max(0., np.max(m["b"][hard] - m["A"][hard] @ theta)) * SCORE_UNIT)
        require(primal <= EPS and fit["solver_valid"] and fit["optimizer_success"], "Invalid saved fit")
        error = np.maximum(0., m["b"][soft] - m["A"][soft] @ theta)
        delta = theta - m["centre"]
        objective = .5 * float(m["soft_weights"] @ (error * error) + PRIOR_MULTIPLIER * (delta @ m["g"] @ delta))
        objective_error = abs(objective - fit["objective"])
        require(objective_error <= 1.e-12, "Objective replay differs")
        coefficients.append(beta)
        summaries.append({
            "fold": fold, "model_sha256": sha(path),
            "training_charts": len(train_rows), "training_families": len(fit["training_families"]),
            "training_TECH_primary": fit["training_primary_counts"].get("TECH", 0),
            "hard_relations": len(hard), "distinct_soft_relations": len(soft),
            "active_error_charts": m["active_chart_count"], "active_error_families": m["active_family_count"],
            "training_selection_and_weights_exact": True, "family_disjoint": True,
            "max_primal_violation_points_from_saved_beta": primal,
            "maximum_coefficient_above_prior": above, "objective_max_abs_error": objective_error,
            "optimizer_converged": True, "lock_precedes_LP_and_fit": True,
        })
        if fold != "full":
            oof[~use] = predict(d["base"][~use], x[~use], beta)[0]
        else:
            full_beta = beta
    oof_error = difference(oof, saved["OOF91"])
    require(oof_error == 0., "OOF predictions differ")
    predictions = {}
    for key, base, xx in (
        ("current91", d["base"], x),
        ("historical97", d["historical_base"], get_x(d["historical_rows"])),
        ("specialists47", d["specialist_base"], get_x(d["specialist_rows"])),
        ("catalogue2640", d["catalogue_base"], np.array([features[i][:8] for i in d["catalogue_ids"]])),
    ):
        score, raw = predict(base, xx, full_beta)
        predictions[key] = {"charts": len(base), "display_max_abs_error": difference(score, saved[key]),
                            "raw_max_abs_error": difference(raw, saved[key + "_raw"]),
                            "five_other_axes_preserved": bool(np.array_equal(score[:, PRESERVED], base[:, PRESERVED]))}
        require(predictions[key]["display_max_abs_error"] == predictions[key]["raw_max_abs_error"] == 0., "Full predictions differ")
        require(predictions[key]["five_other_axes_preserved"], "Non-target axis changed")
    require(saved["catalogue_ids"] == d["catalogue_ids"], "Catalogue population differs")
    runtime = repo / "v57/runtime"
    selection = json.loads((runtime / "selection.json").read_text())
    require(selection["model_checkpoint_sha256"] == sha(rd / "fit-full.json"), "Runtime uses another model")
    require(selection["round_lock_sha256"] == lock_sha, "Runtime uses another lock")
    for name, digest in selection["runtime_header_sha256"].items():
        require(sha(runtime / name) == digest, "Runtime header changed")
    require(sha(runtime / "native.patch") == selection["native_patch_sha256"], "Native patch changed")
    text = (runtime / "return_balance_weights_v57.hpp").read_text()
    body = re.search(r"coefficients\s*=\s*\{([^}]+)\}", text).group(1)
    public_beta = np.array([float(v.strip()) for v in body.split(",") if v.strip()])
    require(np.array_equal(public_beta, full_beta), "Exported product weights differ from saved model")
    report = {
        "schema": "v57-bounded-ordinal-checkpoint-replay-1", "round": "R5", "passed": True,
        "round_lock_sha256": lock_sha, "models_replayed": 6, "saved_coefficient_vectors": 6,
        "unique_saved_coefficient_vectors": len({tuple(b) for b in coefficients}),
        "source_files_hash_verified": len(lock["source_sha256"]),
        "private_inputs_hash_verified": len(lock["private_inputs_sha256"]),
        "training_quantity_max_abs_errors": dict(array_errors),
        "OOF_display_max_abs_error": oof_error, "prediction_replay": predictions,
        "models": summaries, "all_train_selections_and_family_weights_replayed": True,
        "all_original_hard_and_soft_records_preserved": True,
        "all_solve_times_after_lock": True, "all_coefficient_bounds_within_frozen_tolerance": True,
        "coefficient_bound_tolerance": 1.e-12,
        "maximum_coefficient_above_prior": max(s["maximum_coefficient_above_prior"] for s in summaries),
        "maximum_primal_violation_points": max(s["max_primal_violation_points_from_saved_beta"] for s in summaries),
        "public_runtime_weights_exactly_equal_saved_full_model": True,
        "public_runtime_weights_sha256": sha(runtime / "return_balance_weights_v57.hpp"),
        "selected_full_model_sha256": sha(rd / "fit-full.json"),
        "runtime_coefficient_values_trimmed_or_adjusted_after_fit": False,
        "candidate_fits_during_replay": 0, "diagnostic_optimizer_calls_during_replay": 0,
        "whole_catalogue_original_BMS_decode_claimed_by_this_replay": False,
        "replay_script_sha256": sha(Path(__file__)),
    }
    output = public / "replay.json"
    require(not output.exists(), "Replay report already exists")
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n")
    print(json.dumps({k: report[k] for k in ("passed", "models_replayed", "OOF_display_max_abs_error", "maximum_primal_violation_points", "maximum_coefficient_above_prior", "public_runtime_weights_exactly_equal_saved_full_model")}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("metadata", type=Path)
    parser.add_argument("repo", type=Path)
    main(parser.parse_args())
