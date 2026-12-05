"""Cross-check public v57 results, locks and installed source; never fit or read labels.

This is the fixed 1,491-original checkpoint. Later additional originals require a
new report, rather than silently replacing this audit's coverage or results.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
INSTALLED = REPO.parent / "OpenLR2-v57"
PRIOR_ROUND_HASHES = {
    "R1": ("194315880d7370da66b40755c459c2431d7ba1b65e0f8cc3ba21eff2f3d519e8", "44c429e2f6065862f52d037138e255b9d9d5dfe91afcccd4e2952216f6efab52"),
    "R2": ("c1fba6c5f790162ac005c6a0ddb2b4034708e466f7f700ffa2a12503ecca8953", "614c8586836bed0220b2aa7ff41053630ee52efd666ab49c698eca67acf0a05c"),
    "R3": ("1e371824625a2de86ce9732ab4ee3397ae48248df33750684c746007f7fe4b11", "4aee2b5c10c4dc1569c8d0c30c6f1d347ef85c2b5e06993ffda59ff2573fdaf5"),
    "R4": ("8dd83e00ddea6bf356e5c757bbc1a11461d3d8450b8bc938b42240bc53503734", "ffcbcb20afc6b9a57e921fe07c488afbd882573da2d3e26bdd5fa9014a2d6ef4"),
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(value, reason):
    if not value:
        raise ValueError(reason)


def compact_role(record):
    diagnostic = record["legacy_strict_diagnostic"]
    keys = ("charts", "families", "winner_agreement", "all_declared_primary_within80",
            "primary_above_secondary_pairs", "explicit_primary_secondary_pairs")
    return {"core_passed": record["passed"], "core_failures": record["core_failures"],
            "baseline": {k: diagnostic["baseline"]["all"][k] for k in keys},
            "candidate": {k: diagnostic["candidate"]["all"][k] for k in keys},
            "legacy_strict_diagnostic_failures": len(diagnostic["failures"])}


def audit():
    fingerprints = {}

    def read(name):
        path = REPO / name
        fingerprints[name] = sha(path)
        return json.loads(path.read_text())

    ledger = read("v57/model/execution-ledger.json")
    scope = read("v57/balance-scope.json")
    fingerprints["v57/balance-protocol.md"] = sha(REPO / "v57/balance-protocol.md")
    require(scope["protocol_sha256"] == fingerprints["v57/balance-protocol.md"], "Balance scope changed")
    require(scope["new_balance_candidate_fits_at_freeze"] == 0 and not scope["new_balance_candidate_results_viewed"], "New scope was not pre-candidate")
    rounds, all_results = {}, {}
    models, diagnostics = ledger["model_solves"], ledger["diagnostics"]
    require(len(models) == ledger["actual_joint_predictor_solves"] == 30, "Wrong predictor-attempt total")
    require(len(diagnostics) == ledger["diagnostic_LP_calls"] == 18, "Wrong LP total")
    require(ledger["total_optimizer_calls"] == 48, "Wrong optimizer-call total")
    for number in range(1, 6):
        name = f"R{number}"
        folder = f"v57/model/rounds/{name}"
        lock, result = read(folder + "/lock.json"), read(folder + "/results.json")
        all_results[name] = result
        lock_sha = fingerprints[folder + "/lock.json"]
        require(result["round_lock_sha256"] == lock_sha, "Result/lock mismatch")
        if name in PRIOR_ROUND_HASHES:
            require((lock_sha, fingerprints[folder + "/results.json"]) == PRIOR_ROUND_HASHES[name], "Historical round overwritten")
        review_path = lock.get("audit_file", lock.get("auditor_review_file"))
        review_sha = lock.get("audit_sha256", lock.get("auditor_review_sha256"))
        read(review_path)
        require(fingerprints[review_path] == review_sha, "Pre-fit source review changed")
        for source, expected in lock["source_sha256"].items():
            path = REPO / "v57/model" / source
            require(sha(path) == expected, "Executed source no longer matches lock: " + source)
        mm = [item for item in models if item["round"] == name]
        ll = [item for item in diagnostics if item["round"] == name]
        require(len(mm) == 6 and {str(x["fold"]) for x in mm} == {"0", "1", "2", "3", "4", "full"}, "Changed model folds")
        checkpoints = result.get("fit_checkpoint_sha256", result.get("coefficient_checkpoint_sha256"))
        for item in mm + ll:
            require(item["round_lock_sha256"] == lock_sha, "Ledger lock mismatch")
            frozen = datetime.fromisoformat(lock["frozen_utc"])
            start, end = map(datetime.fromisoformat, (item["started_utc"], item["completed_utc"]))
            require(frozen <= start <= end, "Execution predates source lock")
        for item in mm:
            require(item["model_sha256"] == checkpoints[str(item["fold"])], "Ledger/result checkpoint mismatch")
        if number <= 2:
            require(not result["all_research_gates_passed"], "Original rejected round relabelled")
        else:
            require(lock["balance_protocol_sha256"] == scope["protocol_sha256"], "Different balance protocol")
            require(len(ll) == 6, "Missing feasibility calls")
            require(result["balance_core_passed"] == (number == 5), "Round decision changed")
        rounds[name] = {"predictor_attempts": len(mm), "predictor_optimizer_successes": sum(x["optimizer_success"] for x in mm),
                        "predictor_optimizer_statuses": dict(Counter(str(x["optimizer_status"]) for x in mm)),
                        "diagnostic_LPs": len(ll), "feasible_LPs": sum(x["success"] for x in ll),
                        "solver_valid_count": sum(x.get("solver_valid", x["optimizer_success"]) for x in mm),
                        "all_attempts_after_lock": True, "executed_sources_still_exact": len(lock["source_sha256"]),
                        "decision": "balance_core_passed" if number == 5 else "rejected_under_its_frozen_protocol"}
    r5 = all_results["R5"]
    require(r5["all_LPs_feasible"] and r5["all_QPs_solver_valid"] and r5["balance_core_passed"], "R5 core failed")
    require(all(r5[k]["passed"] for k in ("full91", "family_OOF91", "expanded97", "specialists47", "physical")), "R5 component failed")
    require(all(x["improved"] and not x["corrected"] for x in r5["directional_cases"]), "Directional evidence differs")
    replay = read("v57/model/rounds/R5/replay.json")
    require(replay["passed"] and replay["models_replayed"] == 6, "R5 replay incomplete")
    require(replay["OOF_display_max_abs_error"] == 0 and not any(replay["training_quantity_max_abs_errors"].values()), "Non-exact R5 replay")
    require(all(x["display_max_abs_error"] == x["raw_max_abs_error"] == 0 for x in replay["prediction_replay"].values()), "Prediction replay differs")
    require(replay["public_runtime_weights_exactly_equal_saved_full_model"] and not replay["runtime_coefficient_values_trimmed_or_adjusted_after_fit"], "Export adjusted fitted coefficients")
    require(replay["maximum_coefficient_above_prior"] <= replay["coefficient_bound_tolerance"], "Global parameter bound violation")
    require(replay["maximum_primal_violation_points"] <= 1e-9, "R5 order constraint violation")
    require(replay["replay_script_sha256"] == sha(REPO / "v57/model/balance_replay.py"), "Replay source changed")
    selection = read("v57/runtime/selection.json")
    require(selection["model_checkpoint_sha256"] == replay["selected_full_model_sha256"] == r5["fit_checkpoint_sha256"]["full"], "Runtime selects another fit")
    for name, expected in selection["runtime_header_sha256"].items():
        require(sha(REPO / "v57/runtime" / name) == expected, "Runtime header changed")
    require(sha(REPO / "v57/runtime/native.patch") == selection["native_patch_sha256"], "Runtime patch changed")
    installed = read("v57/integration/results/installed.json")
    integration = read("v57/integration/results/final.json")
    require(installed["cache_table"] == integration["cache_table"] == "radar_v57_de9d4ae87de505fc_chart", "Wrong selected cache")
    for name, expected in installed["installed_sha256"].items():
        require(sha(INSTALLED / name) == expected, "Installed source differs: " + name)
    require(integration["unique_charts"] == 14 and len(integration["cache_cases"]) == 8, "Integration denominator changed")
    require(len(integration["gauge_fields_checked_exactly"]) == 12, "Gauge evidence changed")
    require(integration["S_gauge_inputs_and_unrounded_predictions_exact"] and integration["five_unmodified_axes_exact"] and integration["source_evidence_unchanged_after_execution"], "Installed preservation failure")
    require(not integration["windows_game_or_package_build"] and not installed["windows_build_started"], "Unexpected Windows build")
    for case in integration["cache_cases"]:
        for key in ("old7_rejected", "old_tsv_rejected", "non7_preserved", "current_non7_precedence", "native_recalculation_matches", "same_session_reselection", "gauge_metadata_matches", "old_rows_unchanged"):
            require(case["setup"][key], "Cache setup failed: " + key)
        for key in ("no_chart_path", "native_roundtrip", "old_rows_unchanged", "non7_preserved"):
            require(case["reopen"][key], "Cache reopen failed: " + key)
    actual = read("v57/model/rounds/R5/actual-native-1491.json")
    partial = read("v57/motion/source-native-catalogue-partial.json")
    precision = read("v57/motion/precision-validation.json")
    external = read("v57/integration/external-request-status.json")
    require(actual["native_cache_inventory_count_at_snapshot"] == partial["completed_originals"] == precision["actual_originals"] == external["exact_original_files_present"] == 1491, "Partial snapshot changed")
    require(actual["historical144_actual_available"] == 82 and actual["historical144_missing"] == 62, "Role snapshot changed")
    require(actual["available_original_core_gates_passed"] and actual["mixed_fallback_full_regression_passed"], "Actual/mixed core failure")
    require(actual["missing_rows_removed_from_fixed_full_regression"] == 0 and actual["OOF_uses_each_actual_held_chart_features_and_its_saved_fold_coefficients"], "Missing rows removed or OOF model reused")
    require(actual["model_sha256"] == r5["fit_checkpoint_sha256"], "Actual replay changed models")
    require(actual["script_sha256"] == sha(REPO / "v57/model/native_role_replay.py"), "Actual replay source changed")
    require(not actual["whole_144_original_validation_complete"] and not actual["whole_2640_original_validation_claimed"], "Partial evidence presented as full")
    require(partial["requested_public_originals"] == 2640 and partial["unavailable_originals_at_snapshot"] == 1149 and partial["native_computation_failures"] == 0, "Partial original denominator changed")
    require(partial["available_originals_native_preservation_passed"] and not partial["all_native_preservation_passed"], "Partial native evidence mislabelled")
    require(external["parallel_request_automatic_review"] == "rejected" and external["primary_reader_stopped_after_rejection"], "External action status changed")
    require(not external["all_2640_originals_claimed"] and not external["full_actual_catalogue_generated"], "Catalogue completion falsely claimed")
    require(external["integration_sha256"] == fingerprints["v57/integration/results/final.json"], "External status cites different integration")
    preservation = read("v57/audit/preservation-final.json")
    require(preservation["passed"] and not preservation["changed"] and not preservation["branch_push_matches"], "Frozen baseline/workflows changed")
    report = {
        "schema": "v57-public-results-audit-partial-originals-1",
        "checked_kst": datetime.now(ZoneInfo("Asia/Seoul")).isoformat(),
        "status": "available_scope_verified_full_original_catalogue_pending",
        "audit_checks_passed": True,
        "rounds": rounds,
        "execution": {"predictor_attempts": 30, "optimizer_successes": sum(x["optimizer_success"] for x in models),
                      "unsuccessful_predictor_attempts_retained": sum(not x["optimizer_success"] for x in models),
                      "diagnostic_LPs": 18, "feasible_LPs": sum(x["success"] for x in diagnostics), "total_optimizer_calls": 48,
                      "three_output_axes_counted_as_one_joint_fit": True, "LPs_not_counted_as_trained_predictors": True},
        "selected_R5": {"features": 8, "balance_core_passed": True,
                         "roles": {k: compact_role(r5[k]) for k in ("full91", "family_OOF91", "expanded97")},
                         "specialists47": r5["specialists47"], "directional_cases": r5["directional_cases"],
                         "physical": r5["physical"], "clock_based_whole2640_change_distribution": r5["whole2640_vs_v54"]["all"],
                         "whole2640_comparison_is_not_exact_original_BMS_validation": True,
                         "replay_models": replay["models_replayed"], "stored_model_and_public_runtime_exact": True,
                         "maximum_primal_violation_points": replay["maximum_primal_violation_points"],
                         "maximum_coefficient_above_prior": replay["maximum_coefficient_above_prior"],
                         "bounds_are_global_physical_parameters_not_score_caps": True,
                         "new_event_features_used": 0,
                         "TECH_changes_in_fixed2640": 0,
                         "legacy_continuous_diagnostic_failures_are_reported_not_new_core_gates": True},
        "native_integration": {"unique_charts": 14, "actual_originals": 7, "synthetic": 7, "cache_cases": 8,
                               "setup_reopen_phases": 16, "gauge_fields_exact": 12, "five_other_axes_exact": True,
                               "installed_source_files_exact": len(installed["installed_sha256"]), "cache_table": integration["cache_table"],
                               "catalogue_installed_or_promoted": False, "Windows_builds": 0},
        "original_coverage": {"fixed_public_catalogue": 2640, "exact_originals_measured": 1491, "unavailable": 1149,
                              "native_calculation_failures": 0, "fixed_role_union": 144, "available_role_union": 82, "missing_role_union": 62,
                              "cohorts": actual["coverage"],
                              "actual_only": {k: (v if k == "specialists47" else compact_role(v)) for k, v in actual["actual_originals_only"].items()},
                              "explicit_archive_fallback": {k: (v if k == "specialists47" else compact_role(v)) for k, v in actual["fixed_full_populations_with_explicit_archive_fallback"].items()},
                              "missing_rows_removed": 0, "held_actual_inputs_use_saved_fold_model": True,
                              "both_directional_cases_measured_from_actual_originals": all(x["actual_original_available"] for x in actual["directional_cases"])},
        "precision_limits": {"actual_vs_microsecond_maximum_abs": dict(zip(precision["fields"], precision["maximum_absolute_difference"])),
                             "existing_catalogue_vs_same_BMS_v54": partial["existing_catalogue_vs_same_BMS_v54"],
                             "candidate_vs_same_BMS_v54": partial["candidate_vs_same_BMS_v54"],
                             "postfit_boundary_diagnostic": precision["postfit_boundary_diagnostic"],
                             "diagnostic_selection_is_not_new_human_evidence": True},
        "pending": {"external_permission_status": external["status"], "parallel_public_reader_automatic_review": "rejected",
                    "original_reader_stopped": True, "full_actual_2640_catalogue_generated": False,
                    "all_144_roles_validated_on_originals": False, "full_product_adoption_declared_by_auditor": False,
                    "remaining_work": "After authorized access, measure missing public originals and rerun unchanged selected coefficients; generate and verify the full native catalogue separately."},
        "preserved_baseline": preservation,
        "interpretation": ["R5 improves two overdominance margins without changing their wrong winner into a correct one.",
                           "JACK and CHORD common balance changed; TECH is retained, not newly validated as accurate.",
                           "TECH retains 96 unique inherited raw acceleration drops in the fixed 408-pair matrix, with no new/worsened drops; this is explicit under the new balance scope.",
                           "Previously reused role and specialist panels are regression evidence, not independent human accuracy.",
                           "The public catalogue requests and the previously rejected private 2,835-list request are different scopes; the later public helper rejection nevertheless stopped all external retrieval.",
                           "Available-only original validation, full archive regression and actual installed source/cache integration are distinct evidence."],
        "auditor_actions": {"new_fits": 0, "optimizer_calls": 0, "network_requests": 0, "Windows_builds": 0,
                            "product_edits": 0, "private_labels_opened": False, "private_model_files_opened": False,
                            "original_BMS_opened": False, "outside808_opened": False,
                            "private_replay_scope": "Researcher replay source and public aggregate evidence were cross-checked; auditor did not independently open private checkpoints."},
        "public_evidence_sha256": fingerprints, "audit_script_sha256": sha(Path(__file__)),
    }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "results-audit.json")
    args = parser.parse_args()
    output = args.output.resolve()
    require(output.is_relative_to(HERE) and not output.exists(), "Use a new audit output file")
    report = audit()
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n")
    print(json.dumps({"status": report["status"], "execution": report["execution"],
                      "checks_passed": report["audit_checks_passed"], "sha256": sha(output)}, ensure_ascii=False))
