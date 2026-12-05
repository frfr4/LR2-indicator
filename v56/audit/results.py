"""Independently apply frozen v56 inequalities to public aggregate results.

This is an accounting/decision audit, not a second raw-target accuracy study.
No private target, prediction, coefficient, BMS or outside-808 file is opened.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
GAUGE = HERE.parent / "gauge"
NOTES = HERE.parent / "notes"
EPS = 1e-9
INPUTS = {}
CHECKS = []


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    if not path.is_relative_to(REPO):
        raise ValueError("Only public repository aggregate inputs are permitted")
    INPUTS[str(path.relative_to(REPO))] = digest(path)
    result = json.loads(path.read_text(), parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
    def finite(value):
        if isinstance(value, float):
            assert math.isfinite(value)
        elif isinstance(value, list):
            for item in value: finite(item)
        elif isinstance(value, dict):
            for item in value.values(): finite(item)
    finite(result)
    return result


def compare(kind, model, split, group, metric, baseline, candidate, direction):
    if direction == "no_increase":
        passed = candidate <= baseline + EPS
    elif direction == "exact":
        passed = candidate == baseline
    else:
        assert direction == "no_decrease"
        passed = candidate >= baseline
    CHECKS.append(dict(kind=kind, model=model, split=split, group=group, metric=metric,
                       baseline=baseline, candidate=candidate, delta=candidate-baseline,
                       direction=direction, passed=passed))
    return passed


def compare_gauge(model, split, candidate, baseline, frozen):
    decisions = {}
    for lamp in ("easy", "hard", "gap"):
        assert set(candidate[lamp]) == set(baseline[lamp]) == set(frozen[lamp])
        for group, reference in baseline[lamp].items():
            value = candidate[lamp][group]
            for key in ("n", "families"):
                assert value[key] == reference[key] == frozen[lamp][group][key]
            assert value["verified"] == reference["verified"] == bool(reference["n"])
            if not reference["verified"] or group == "baseline_exact":
                continue
            fields = ("mae",) if group.startswith("baseline_") else ("mae", "p90", "maximum")
            for field in fields:
                decisions[f"{lamp}/{group}/{field}"] = compare("gauge", model, split, lamp+"/"+group,
                    field, reference[field], value[field], "no_increase")
            if lamp != "gap":
                assert value["strict_eligible"] == reference["strict_eligible"]
                decisions[f"{lamp}/{group}/strict_hits"] = compare("gauge", model, split, lamp+"/"+group,
                    "strict_hits", reference["strict_hits"], value["strict_hits"], "no_decrease")
    assert candidate["both_strict"]["n"] == baseline["both_strict"]["n"]
    decisions["both_strict/hits"] = compare("gauge", model, split, "both_strict", "hits",
        baseline["both_strict"]["hits"], candidate["both_strict"]["hits"], "no_decrease")
    return decisions


def gauge_audit(partial):
    protocol = read(GAUGE / "protocol.json")
    for path, expected in protocol["source_sha256"].items():
        assert digest(REPO / path) == expected, path
    baselines = {split: read(GAUGE / "results" / f"S_split{split}.json") for split in (0, 1)}
    frozen_base = read(GAUGE / "baseline-metrics.json")
    for split, base in baselines.items():
        assert base["original_S_maximum_reproduction_difference"] <= EPS
        assert base["metrics"] == frozen_base["metrics"][str(split)]
    grouped = {}
    result_count = 0
    counted_fits = 0
    for path in sorted((GAUGE / "results").glob("*_split[01].json")):
        result = read(path)
        model, split = result["model"], result["split"]
        result_count += 1
        base = baselines[split]
        assert result["protocol_sha256"] == digest(GAUGE / "protocol.json")
        assert result["dataset_sha256"] == protocol["development_sha256"]
        assert result["fold_sha256"] == base["fold_sha256"]
        assert result["hyperparameters"] == protocol["optimizer"]["spec"]
        assert result["blend"] == protocol["optimizer"]["existing_blend"]
        assert not result["outside808_opened"] and not result["product_installed"]
        assert result["zero_extension_design_equals_FP_CONTROL"]
        assert len(result["folds"]) == 5
        assert {f["fold"] for f in result["folds"]} == set(range(5))
        assert sum(f["test_charts"] for f in result["folds"]) == 2023
        assert sum(f["test_families"] for f in result["folds"]) == 1394
        for f, original in zip(result["folds"], base["folds"]):
            assert f["train_charts"] + f["test_charts"] == 2023
            assert f["train_families"] + f["test_families"] == 1394
            for key in ("fold", "train_charts", "test_charts", "train_families", "test_families", "reference_targets", "auxiliary_sha256"):
                assert f[key] == original[key]
        decisions = compare_gauge(model, split, result["metrics"], base["metrics"], protocol["frozen_denominators"][str(split)])
        failures = [key for key, passed in decisions.items() if not passed]
        assert decisions == result["development_gate"]["checks"]
        assert set(failures) == set(result["development_gate"]["failures"])
        assert (not failures) == result["development_gate"]["passed"]
        causal = result["causal_controls"]
        assert causal["comparisons"] == 4 and 0 <= causal["raises"] <= 4
        assert causal["passed"] == (causal["raises"] == 0)
        assert causal["passed"] == (causal["maximum_positive_change"] <= EPS)
        compare("gauge_causal", model, split, "two_TOTAL_controls", "neutral_raises", 0, causal["raises"], "exact")
        passed = not failures and causal["passed"]
        assert passed == result["adoption_gate_passed"]
        executed = result["cumulative_executed_lamp_fits"]
        assert executed == (20 if model == "S" else 10)
        assert 0 <= result["newly_executed_lamp_fits"] <= executed
        counted_fits += executed
        grouped.setdefault(model, {})[str(split)] = {
            "metric_conditions": len(decisions), "failed_metric_conditions": len(failures),
            "causal_raises": causal["raises"], "development_and_causal_passed": passed,
            "actual_lamp_fits_in_checkpoint": executed,
            "mean_absolute_error": {lamp: result["metrics"][lamp]["all"]["mae"] for lamp in ("easy", "hard", "gap")},
            "strict_hits": {lamp: result["metrics"][lamp]["all"]["strict_hits"] for lamp in ("easy", "hard")},
            "checkpoint_digest": result["digest"],
        }
    if not partial:
        assert set(protocol["models"]).issubset(grouped)
        assert len(set(grouped) - {"S", "FP_CONTROL"}) >= 5
        assert all(set(splits) == {"0", "1"} for splits in grouped.values())
        assert counted_fits >= 160
    accounting = {"verified": False, "reason": "Awaiting completed public ledger"}
    if (GAUGE / "execution.json").exists():
        execution = read(GAUGE / "execution.json")
        ledger_path = GAUGE / "fit-ledger.tsv"
        INPUTS[str(ledger_path.relative_to(REPO))] = digest(ledger_path)
        assert digest(ledger_path) == execution["ledger_sha256"]
        ledger = list(csv.DictReader(io.StringIO(ledger_path.read_text()), delimiter="\t"))
        assert len(ledger) == execution["actual_lamp_fits"] == execution["models_saved"]
        if execution["actual_lamp_fits"] == counted_fits:
            cells = {(r["model"], r["split"], r["fold"], r["gauge"], r["role"]) for r in ledger}
            assert len(cells) == len(ledger)
            expected_cells = {(model, str(split), str(fold), lamp, role)
                for model in grouped for split in (0, 1) for fold in range(5) for lamp in ("easy", "hard")
                for role in (("S_reproduction", "R_reproduction") if model == "S"
                             else ("fixed_price_control",) if model == "FP_CONTROL"
                             else ("neutral_motion_candidate",))}
            assert cells == expected_cells
            roles = dict(Counter(r["role"] for r in ledger))
            assert roles == execution["by_role"]
            assert execution["all_fold_coefficients_saved"]
            assert execution["completed_model_split_runs"] == result_count
            assert execution["completed_motion_candidate_specifications"] == len(grouped)-2
            adaptive = read(GAUGE / "adaptive-protocol.json") if (GAUGE / "adaptive-protocol.json").exists() else None
            for row in ledger:
                result = read(GAUGE / "results" / f'{row["model"]}_split{row["split"]}.json')
                assert row["checkpoint_directory"] == result["digest"]
                assert row["checkpoint_sha256"] == result["folds"][int(row["fold"])]["checkpoint_sha256"]
                assert len(row["model_arrays_sha256"]) == 64
                cutoff = protocol["locked_KST"]
                if row["model"] not in protocol["models"]:
                    assert adaptive and adaptive["model"] == row["model"]
                    assert result["adaptive_protocol_sha256"] == digest(GAUGE / "adaptive-protocol.json")
                    assert digest(REPO / adaptive["feature_source"]) == adaptive["feature_source_sha256"]
                    cutoff = adaptive["locked_KST"]
                finished_seconds = int(row["finished_ns"]) / 1e9
                assert finished_seconds > datetime.fromisoformat(cutoff).timestamp()
                assert abs(datetime.fromisoformat(row["finished_KST"]).timestamp()-finished_seconds) < 2e-6
            for model, values in execution["models"].items():
                reports = [read(GAUGE / "results" / f"{model}_split{split}.json") for split in (0, 1)]
                for lamp in ("easy", "hard", "gap"):
                    expected_mean = sum(r["metrics"][lamp]["all"]["mae"] for r in reports)/2
                    assert abs(values["mean_MAE"][lamp]-expected_mean) <= 1e-14
                assert values["causal_raises"] == sum(r["causal_controls"]["raises"] for r in reports)
                assert values["failed_metric_conditions"] == sum(len(r["development_gate"]["failures"]) for r in reports)
                assert values["development_and_causal_passed"] == all(r["adoption_gate_passed"] for r in reports)
            assert execution["Windows_builds"] == execution["new_human_accuracy_evaluations"] == execution["outside808_accuracy_evaluations"] == execution["product_integrations"] == 0
            accounting = {"verified": True, "actual_lamp_fits": len(ledger), "by_role": roles,
                          "fit_completion_after_lock": True, "saved_coefficient_hashes": len(ledger),
                          "raw_coefficient_arrays_read_by_auditor": False}
        elif not partial:
            raise AssertionError("Final ledger does not account for every reported checkpoint")
    elif not partial:
        raise AssertionError("Final public execution ledger missing")
    return dict(models=grouped, result_files=result_count, checkpoint_lamp_fits=counted_fits,
                ledger_verified=accounting["verified"], accounting=accounting, independent_raw_metric_recomputation=False,
                original_S_is_adoption_baseline=True, outside808_opened=False)


def notes_audit(partial):
    protocol = read(NOTES / "protocol.json")
    baseline = read(NOTES / "baseline-role-regression.json")["groups"]
    assert baseline["all"]["charts"] == 91 and baseline["all"]["families"] == 87
    assert baseline["all"]["winner_agreement"] == 89
    assert baseline["source_band_unknown"]["charts"] == 18
    family_folds = read(REPO / "v55/notes/evidence.json")["fold_family_counts"]
    reports, all_events = [], []
    paths = sorted(NOTES.glob("R*-evaluation.json"), key=lambda p: int(p.name.split("-")[0][1:]))
    if not partial: assert len(paths) >= 4
    for path in paths:
        result = read(path)
        stage = result["round"]
        adaptive_constrained = result["schema"] in ("v56-notes-adaptive-R5-result-1", "v56-notes-adaptive-R6-result-1")
        lock_path = NOTES / (stage+"-lock.json")
        lock = read(lock_path)
        assert result["lock_sha256"] == digest(lock_path)
        if adaptive_constrained:
            adaptive_protocol = read(NOTES / (stage+"-protocol.json"))
            assert result["source_protocol_sha256"] == digest(NOTES / (stage+"-protocol.json"))
            assert result["parameter_configurations"] == adaptive_protocol["parameter_configurations"] == 1
            assert result["actual_new_fits"] == adaptive_protocol.get("planned_fits", adaptive_protocol.get("planned_new_fits")) == 6
            prior_fits = 72 if stage == "R5" else 78
            assert result["prior_round_fits"] == prior_fits and result["total_actual_candidate_fits"] == prior_fits+6
            snapshot = "R1-R4-completion.json" if stage == "R5" else "R1-R5-completion.json"
            snapshot_sha = adaptive_protocol.get("previous_round_snapshot_sha256", adaptive_protocol.get("previous_snapshot_sha256"))
            assert digest(NOTES / snapshot) == snapshot_sha
            lock = {**lock, "source_sha256": lock["files_sha256"], "planned_fits": lock["planned_new_fits"],
                    "ridge_values": [None], "prior_round": None}
            # Normalize only the in-memory audit view of the distinct adaptive schema.
            # No researcher result file or frozen lock is rewritten.
            one = {key: result[key] for key in ("key", "historical_direct", "family_OOF_development",
                "historical_gate_failures", "new_failed_old_matches", "fixed_old_failures")}
            one["ridge"] = None
            cat = result["whole_timed_catalogue"]
            result = {**result, "actual_fits": result["actual_new_fits"], "fold_coefficients_saved": 5,
                "full_coefficients_saved": 1, "settings": [one], "selected": result["key"], "selected_result": one,
                "whole_timed_catalogue": {**cat, "notes_decreased": cat["decreased"],
                    "notes_increased": cat["increased"], "notes_same": cat["same"]}}
        for name, expected in lock["source_sha256"].items():
            assert digest(NOTES / name) == expected, name
        if lock["prior_round"]:
            assert digest(NOTES / (lock["prior_round"]+"-evaluation.json")) == lock["prior_round_result_sha256"]
        ledger = read(NOTES / (stage+"-fit-ledger.json"))
        events = ledger["runs"]
        assert len(events) == ledger["actual_fits"] == result["actual_fits"] == lock["planned_fits"]
        expected = {(ridge, fold) for ridge in lock["ridge_values"] for fold in (-1, 0, 1, 2, 3, 4)}
        assert {(e.get("ridge"), e["held_family_fold"]) for e in events} == expected
        assert len(events) == len(expected)
        for event in events:
            assert event["round"] == stage and event["status"] == "completed"
            assert event["round_lock_sha256"] == digest(lock_path)
            assert datetime.fromisoformat(lock["frozen_utc"]) <= datetime.fromisoformat(event["started_utc"]) <= datetime.fromisoformat(event["completed_utc"])
            assert len(event["model_sha256"]) == 64
            held = event["held_family_fold"]
            assert event["training_families"] == (87 if held < 0 else 87-family_folds[str(held)])
            assert event["training_charts"] == 91 if held < 0 else 0 < event["training_charts"] < 91
            if adaptive_constrained:
                assert event["solver"] == "SLSQP" and event["converged"]
                assert event["constraint_violation"] <= 1e-8
                assert event["minimum_nonnegative_coefficient"] >= 0
            if stage == "R6":
                assert 0 <= event["gram_rank"] <= 64
                expected_tolerance = 64*(2**-52)*max(1., event["gram_maximum_eigenvalue"])
                assert abs(event["rank_tolerance"]-expected_tolerance) <= 1e-20
                assert event["gram_minimum_eigenvalue"] >= -event["rank_tolerance"]
                assert event["physical_score_unit"] == 100
                assert event["parameter_tie_break"] >= 0
                assert (event["parameter_tie_break"] == 0) == (event["gram_rank"] == 64)
        assert result["fold_coefficients_saved"] == sum(e["held_family_fold"] >= 0 for e in events)
        assert result["full_coefficients_saved"] == sum(e["held_family_fold"] < 0 for e in events)
        all_events += events
        for setting in result["settings"]:
            direct, oof = setting["historical_direct"], setting["family_OOF_development"]
            assert set(direct) == set(oof) == set(baseline)
            expected_failures = []
            old_fail = setting["new_failed_old_matches"]
            fixed = setting["fixed_old_failures"]
            assert 0 <= old_fail <= 89 and 0 <= fixed <= 2
            assert 89-old_fail+fixed == direct["all"]["winner_agreement"]
            if old_fail: expected_failures.append({"gate": "no_new_historical_failures", "count": old_fail})
            compare("notes_old_matches", setting["key"], "direct", "old89", "new_failures", 0, old_fail, "exact")
            for group, reference in baseline.items():
                value, heldout = direct[group], oof[group]
                for key in ("charts", "families"):
                    assert value[key] == heldout[key] == reference[key]
                if not reference["charts"]:
                    assert value["status"] == heldout["status"] == "unvalidated_empty_stratum"
                    continue
                for field in ("winner_agreement", "all_declared_primary_within80", "normalized_order_regret_mean", "normalized_order_regret_p90", "normalized_order_regret_max"):
                    direction = "no_increase" if field.startswith("normalized_") else "no_decrease"
                    passed = compare("notes_historical_regression", setting["key"], "direct", group, field, reference[field], value[field], direction)
                    if not passed: expected_failures.append(dict(group=group, metric=field, baseline=reference[field], candidate=value[field]))
            assert expected_failures == setting["historical_gate_failures"]
        chosen = min(result["settings"], key=lambda item: (-item["family_OOF_development"]["all"]["winner_agreement"],
            item["family_OOF_development"]["all"]["normalized_order_regret_mean"], lock["ridge_values"].index(item["ridge"])))
        assert chosen["key"] == result["selected"] and chosen == result["selected_result"]
        motion, prefix, gauge = result["physical_matrix"], result["prior_hand_recovery"], result["gauge_only_controls"]
        assert motion["conditions"] == 1116 and prefix["conditions"] == 288
        assert prefix["baseline_positive"] == 228 and prefix["baseline_negative"] == 44
        assert prefix["native_basis_without_max_error"] <= EPS and prefix["native_basis_with_max_error"] <= EPS
        physical_conditions = {
            "pure_zero": motion["pure_zero"]["nonzero"],
            "canonical_positive": motion["canonical_positive"]["not_positive"],
            "scratch_invariance": motion["scratch_only_addition"]["raw_changes_over_epsilon"],
            "suffix_invariance": motion["separate_pure_suffix"]["raw_changes_over_epsilon"],
            "new_NOTES_raw_speed_drops": motion["notes_speed_raw"]["new_inversions_vs_v54"],
            "new_NOTES_display_speed_drops": motion["notes_speed_display"]["new_inversions_vs_v54"],
            "JACK_raw_speed_drops": motion["unchanged_native_jack_speed"]["raw_decreases"],
            "JACK_display_speed_drops": motion["unchanged_native_jack_speed"]["display_decreases"],
        }
        assert motion["measured_motion_gates_passed"] == (not any(physical_conditions.values()))
        for name, value in physical_conditions.items(): compare("notes_physical", stage, "selected", "motion", name, 0, value, "exact")
        compare("notes_physical", stage, "selected", "prefix", "lost_positive", 0, prefix["lost_positive"], "exact")
        compare("notes_physical", stage, "selected", "prefix", "new_negative", 0, prefix["new_negative_vs_baseline"], "exact")
        assert gauge["originals"] == 2 and gauge["conditions"] == 48 and gauge["paired_total_controls"] == 24
        invariant = compare("notes_causal", stage, "selected", "TOTAL", "new60_difference", 0, gauge["new60feature_max_TOTAL_difference"], "exact")
        safe = compare("notes_causal", stage, "selected", "TOTAL", "neutral_raises", 0, gauge["neutralized_physical_increases"], "exact")
        assert safe == (gauge["neutralized_maximum_change"] <= EPS)
        passed = not chosen["historical_gate_failures"] and not any(physical_conditions.values()) and not prefix["lost_positive"] and not prefix["new_negative_vs_baseline"] and invariant and safe
        assert passed == result["research_gates_passed"]
        assert result["new_human_labels"] == result["windows_builds"] == 0
        assert result["product_accepted"] is False
        catalogue = result["whole_timed_catalogue"]
        assert catalogue["charts"] == sum(catalogue[key] for key in ("notes_decreased", "notes_increased", "notes_same")) == 2640
        reports.append(dict(round=stage, selected=result["selected"], actual_fits=len(events),
            direct=chosen["historical_direct"]["all"], OOF=chosen["family_OOF_development"]["all"],
            new_failed_old_matches=chosen["new_failed_old_matches"],
            historical_failed_conditions=len(chosen["historical_gate_failures"]),
            physical_passed=not any(physical_conditions.values()), prefix_lost=prefix["lost_positive"],
            neutral_raises=gauge["neutralized_physical_increases"], research_passed=passed,
            native_product_integrated=False))
    diagnosis_calls = 0
    if (NOTES / "R5-diagnosis.json").exists():
        diagnosis = read(NOTES / "R5-diagnosis.json")
        diagnosis_calls = diagnosis["LP_feasibility_calls"]
        assert len(diagnosis["feasibility"]) == diagnosis_calls == 6
        assert {item["held_family_fold"] for item in diagnosis["feasibility"]} == {-1, 0, 1, 2, 3, 4}
        assert diagnosis["new_candidate_fits"] == 0 and diagnosis["candidate_fits_before"] == 72
        assert all(item["feasible"] and item["minimum_constraint_slack"] >= -1e-8 for item in diagnosis["feasibility"])
        assert digest(NOTES / "diagnose_r5.py") == diagnosis["source_sha256"]
    if not partial:
        assert len(reports) == 6 and len(all_events) == 84
    return dict(rounds=reports, actual_optimizer_fits=len(all_events),
                OOF_fits=sum(e["held_family_fold"] >= 0 for e in all_events),
                full_fits=sum(e["held_family_fold"] < 0 for e in all_events),
                separate_diagnostic_LP_calls=diagnosis_calls,
                all_notes_optimizer_calls=len(all_events)+diagnosis_calls,
                optimizer_calls_are_recorded_not_reexecuted=True,
                row_level_failure_intersections_recomputed=False,
                raw_models_or_individual_targets_opened=False)


def preservation_audit():
    baseline = read(HERE / "baseline-manifest.json")
    collections = {"product": baseline["product_source_sha256"], "historical_v55": baseline["historical_v55_sha256"]}
    counts = {}
    for kind, files in collections.items():
        for name, expected in files.items(): assert digest(REPO / name) == expected, name
        counts[kind] = len(files)
    runtime = REPO.parent / "OpenLR2-v54-final"
    for name, expected in {**baseline["native_header_sha256"], **baseline["runtime_installed_sha256"]}.items():
        assert digest(runtime / name) == expected, name
    counts["native_headers"] = len(baseline["native_header_sha256"])
    counts["runtime_installed"] = len(baseline["runtime_installed_sha256"])
    workflow = read(HERE / "workflow-check.json")
    for item in workflow["workflows"]: assert digest(REPO / item["path"]) == item["sha256"]
    counts["workflows"] = len(workflow["workflows"])
    return dict(unchanged_file_counts=counts, passed=True)


def supplemental_audit(partial):
    result = {"scope": "Researcher raw-replay reports checked for counts, hashes and consistency; auditor does not reopen private arrays."}
    if (GAUGE / "completion.json").exists():
        complete = read(GAUGE / "completion.json")
        for name, expected in complete["artifact_sha256"].items():
            assert digest(REPO / name) == expected, name
        replay = read(GAUGE / "verification.json")
        assert digest(GAUGE / "verify.py") == replay["source_sha256"]
        assert replay["lamp_models_replayed"] == complete["actual_lamp_fits"] == 160
        assert replay["frozen_price_matrices_exact"] == 120
        for key in ("assembled_prediction_maximum_difference", "raw_prediction_maximum_difference", "center_maximum_difference", "mean_maximum_difference", "family_leakage", "new_fits", "Windows_builds", "product_integrations"):
            assert replay[key] == 0
        assert all(all(item[key] for key in ("causal_guard_exact", "metrics_exact", "model_replay")) for item in replay["model_split_runs"])
        execution = read(GAUGE / "execution.json")
        candidates = [value for key, value in execution["models"].items() if key not in ("S", "FP_CONTROL")]
        assert len(candidates) == complete["completed_candidate_specifications"] == 5
        assert sum(value["causal_raises"] for value in candidates) == complete["candidate_causal_raises"] == 28
        assert sum(value["failed_metric_conditions"] for value in candidates) == complete["candidate_failed_metric_conditions"] == 659
        assert all(not value["development_and_causal_passed"] for value in candidates)
        result["gauge"] = {"completion_artifact_hashes_checked": len(complete["artifact_sha256"]),
            "researcher_models_replayed": 160, "researcher_exact_frozen_price_matrices": 120,
            "candidate_failed_metric_conditions": 659, "candidate_causal_raises": 28,
            "candidate_causal_comparisons": 40, "independent_raw_replay_by_auditor": False}
    elif not partial:
        raise AssertionError("Gauge completion snapshot missing")
    initial = read(NOTES / "R1-R4-completion.json")
    for name, expected in initial["files_sha256"].items():
        assert digest(NOTES / name) == expected, name
    validation = read(NOTES / "validation.json")
    assert validation["actual_fits"] == initial["actual_fits"] == 72
    assert digest(NOTES / initial["source_snapshot"]) == validation["executed_train_source_sha256"]
    assert digest(NOTES / "validate.py") == validation["validation_source_sha256"]
    assert validation["OOF_models"] == 60 and validation["full_models"] == 12
    assert validation["all72coefficients_saved_and_replayed"]
    for key in ("direct_raw_max_replay_difference", "OOF_raw_max_replay_difference", "selected_catalogue_raw_max_replay_difference", "validation_additional_fits", "new_human_labels", "windows_builds"):
        assert validation[key] == 0
    ledger = read(NOTES / "fit-ledger.json")
    rounds = [read(NOTES / f"R{stage}-fit-ledger.json") for stage in range(1, 5)]
    assert ledger["runs"] == [event for one in rounds for event in one["runs"]]
    assert len(ledger["runs"]) == ledger["actual_optimizer_calls"] == 72
    assert ledger["family_OOF_fits"] == 60 and ledger["whole_role_fits"] == 12
    all_settings = read(NOTES / "all-settings-evaluation.json")
    assert len(all_settings["settings"]) == all_settings["full2640catalogues_recomputed"] == 12
    assert all_settings["new_fits_during_validation"] == 0
    selected_consistency = 0
    for item in all_settings["settings"]:
        original = read(NOTES / (item["round"]+"-evaluation.json"))
        entry = next(value for value in original["settings"] if value["key"] == item["key"])
        assert item["historical_gate_failures"] == entry["historical_gate_failures"]
        assert item["historical_winner_agreement"] == entry["historical_direct"]["all"]["winner_agreement"]
        assert item["family_OOF_winner_agreement"] == entry["family_OOF_development"]["all"]["winner_agreement"]
        assert item["new_failed_old_matches"] == entry["new_failed_old_matches"]
        assert item["fixed_old_failures"] == entry["fixed_old_failures"]
        assert item["selected"] == (original["selected"] == item["key"])
        catalog = item["catalogue"]
        assert catalog["charts"] == sum(catalog[key] for key in ("decreased", "increased", "same")) == 2640
        motion, prefix, gauge = item["physical_matrix"], item["prefix"], item["gauge_only_controls"]
        if item["selected"]:
            assert motion == original["physical_matrix"]
            assert prefix == original["prior_hand_recovery"]
            assert gauge == original["gauge_only_controls"]
            selected_consistency += 1
        terms = {
            "pure_zero": motion["pure_zero"]["nonzero"],
            "canonical_positive": motion["canonical_positive"]["not_positive"],
            "scratch": motion["scratch_only_addition"]["raw_changes_over_epsilon"],
            "suffix": motion["separate_pure_suffix"]["raw_changes_over_epsilon"],
            "new_NOTES_raw_drop": motion["notes_speed_raw"]["new_inversions_vs_v54"],
            "new_NOTES_display_drop": motion["notes_speed_display"]["new_inversions_vs_v54"],
            "JACK_raw_drop": motion["unchanged_native_jack_speed"]["raw_decreases"],
            "JACK_display_drop": motion["unchanged_native_jack_speed"]["display_decreases"],
            "prefix_lost": prefix["lost_positive"],
            "prefix_new_negative": prefix["new_negative_vs_baseline"],
            "new60_TOTAL_difference": gauge["new60feature_max_TOTAL_difference"],
            "neutral_increases": gauge["neutralized_physical_increases"],
        }
        if not item["selected"]:
            for name, value in terms.items():
                compare("notes_unselected_physical_causal", item["key"], "full", "controls", name, 0, value, "exact")
        passed = not entry["historical_gate_failures"] and not any(terms.values())
        assert passed == item["research_gates_passed"]
        assert item["product_accepted"] is False
    assert selected_consistency == 4
    result["notes_initial"] = {"completion_artifact_hashes_checked": len(initial["files_sha256"]),
        "researcher_models_replayed": 72, "fold_models": 60, "full_models": 12,
        "all_twelve_full_catalogues_rows": 2640, "all_twelve_settings_controls_checked": True,
        "nonselected_prefix_failures": [
            {"setting": item["key"], "lost_positive": item["prefix"]["lost_positive"],
             "new_negative": item["prefix"]["new_negative_vs_baseline"]}
            for item in all_settings["settings"] if not item["selected"]
            and (item["prefix"]["lost_positive"] or item["prefix"]["new_negative_vs_baseline"])],
        "independent_raw_replay_by_auditor": False}
    if (NOTES / "completion.json").exists():
        previous = read(NOTES / "R1-R5-completion.json")
        assert previous["candidate_fits"] == 78 and previous["diagnostic_LP_calls"] == 6
        assert previous["optimizer_calls"] == 84
        assert previous["initial72_snapshot_sha256"] == digest(NOTES / "R1-R4-completion.json")
        for name, expected in previous["files_sha256"].items():
            assert digest(NOTES / name) == expected, name
        adaptive_replays = []
        for stage, prior in (("R5", 72), ("R6", 78)):
            replay = read(NOTES / (stage+"-validation.json"))
            assert digest(NOTES / ("validate_"+stage.lower()+".py")) == replay["source_sha256"]
            assert replay["adaptive_candidate_fits"] == 6 and replay["initial_candidate_fits"] == prior
            assert replay["total_candidate_fits"] == prior+6
            assert replay["separate_diagnostic_LP_calls"] == 6 and replay["total_optimizer_calls"] == prior+12
            for key in ("all6constrained_coefficients_saved_and_replayed", "all_guard_aggregates_replayed",
                        "folds_disjoint", "all_fits_after_lock", "same91roles_and2640catalogue"):
                assert replay[key]
            assert replay["all_original72_files_unchanged" if stage == "R5" else "all_first78_files_unchanged"]
            for key in ("training_only_normalization_max_error", "direct_raw_replay_max_error",
                        "OOF_raw_replay_max_error", "catalogue_raw_replay_max_error", "new_model_fits_during_validation"):
                assert replay[key] == 0
            assert 0 <= replay["training_constraints_max_primal_violation"] <= 1e-8
            assert not replay["product_accepted"] and not replay["native_product_integration"]
            if stage == "R6":
                assert replay["training_Gram_max_replay_error"] == replay["metric_max_replay_error"] == 0
                events = read(NOTES / "R6-fit-ledger.json")["runs"]
                assert replay["fold_Gram_ranks"] == [event["gram_rank"] for event in events]
                assert replay["fixed_tie_breaks"] == [event["parameter_tie_break"] for event in events]
                assert replay["fold_Gram_ranks"] == [64]*6 and replay["fixed_tie_breaks"] == [0]*6
            adaptive_replays.append({"round": stage, "researcher_models_replayed": 6,
                "training_constraint_maximum_violation": replay["training_constraints_max_primal_violation"],
                "researcher_train_only_statistics_replayed": True})
        complete = read(NOTES / "completion.json")
        for name, expected in complete["files_sha256"].items():
            assert digest(NOTES / name) == expected, name
        assert digest(NOTES / "summary.json") == complete["summary_sha256"]
        assert complete["candidate_fits"] == 84 and complete["diagnostic_LP_calls"] == 6
        assert complete["optimizer_calls"] == 90 and complete["product_unchanged"]
        assert not complete["private_coefficients_exported"]
        final_ledger = read(NOTES / "fit-ledger-final.json")
        assert final_ledger["candidate_fits"] == 84 and final_ledger["family_OOF"] == 70
        assert final_ledger["full_role_fits"] == final_ledger["parameter_configurations"] == 14
        assert final_ledger["substantive_learning_rounds"] == final_ledger["LP_diagnostic_calls"] == 6
        assert final_ledger["total_optimizer_calls"] == 90 and final_ledger["validation_fits"] == 0
        for key, name in (("initial72_ledger_sha256", "fit-ledger.json"),
                          ("R5_6_ledger_sha256", "R5-fit-ledger.json"),
                          ("R6_6_ledger_sha256", "R6-fit-ledger.json"),
                          ("diagnostic6_ledger_sha256", "R5-diagnosis.json")):
            assert final_ledger[key] == digest(NOTES / name), name
        summary = read(NOTES / "summary.json")
        assert summary["candidate_fits"] == 84 and summary["family_OOF_fits"] == 70
        assert summary["whole_role_fits"] == summary["parameter_configurations"] == 14
        assert summary["diagnostic_LP_calls"] == 6 and summary["total_optimizer_calls"] == 90
        assert summary["substantive_rounds"] == len(summary["rounds"]) == 6
        assert summary["all84model_coefficients_saved_private"]
        assert summary["full_catalogue_each_setting"] == 2640 and summary["total_full_catalogue_settings"] == 14
        assert summary["physical_matrix_conditions"] == 1116 and summary["prefix_comparisons"] == 288
        assert summary["gauge_only_conditions"] == 48
        for key in ("adopted", "new_human_labels", "Windows_builds", "outside808_targets_opened"):
            assert summary[key] == 0
        for item in summary["rounds"]:
            original = read(NOTES / (item["round"]+"-evaluation.json"))
            chosen = original["selected_result"] if "selected_result" in original else original
            assert item["historical_direct"] == chosen["historical_direct"]["all"]
            assert item["family_OOF_development"] == chosen["family_OOF_development"]["all"]
            assert item["historical_gate_failures"] == len(chosen["historical_gate_failures"])
            assert item["new_failed_old_matches"] == chosen["new_failed_old_matches"]
            assert item["prefix_positive_lost"] == original["prior_hand_recovery"]["lost_positive"]
            causal = original["gauge_only_controls"]
            assert item["gauge_neutral_increases"] == causal["neutralized_physical_increases"] == 24
            assert item["gauge_neutral_minimum_change"] == causal["neutralized_minimum_change"]
            assert item["gauge_neutral_maximum_change"] == causal["neutralized_maximum_change"]
            assert item["accepted"] == original["research_gates_passed"] == original["product_accepted"] == False
        assert all(not item["research_gates_passed"] for item in all_settings["settings"])
        result["notes_final"] = {"completion_artifact_hashes_checked": len(complete["files_sha256"]),
            "previous78_snapshot_artifact_hashes_checked": len(previous["files_sha256"]),
            "researcher_models_replayed": 84, "fold_models": 70, "full_models": 14,
            "adaptive_replays": adaptive_replays, "diagnostic_LP_calls_separate": 6,
            "all_fourteen_settings_rejected": True, "native_product_integrations": 0,
            "R6_training_Gram_and_metric_replay_difference": 0,
            "R6_all_six_Gram_full_rank_and_tie_break_zero": True,
            "independent_raw_replay_by_auditor": False}
    elif not partial:
        raise AssertionError("Final NOTES completion snapshot missing")
    initial_audit = read(HERE / "initial-rounds-audit.json")
    assert initial_audit["audit_source_sha256"] == digest(HERE / "results_initial.py")
    result["initial_audit_source_snapshot_preserved"] = True
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partial", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = {"schema": "v56-independent-aggregate-audit-1", "partial": args.partial,
              "checked_utc": datetime.now(timezone.utc).isoformat(),
              "gauge": gauge_audit(args.partial), "notes": notes_audit(args.partial),
              "preservation": preservation_audit(), "supplemental": supplemental_audit(args.partial)}
    result["decision_conditions"] = len(CHECKS)
    result["failed_conditions"] = dict(Counter(row["kind"] for row in CHECKS if not row["passed"]))
    gauge_fits = result["gauge"]["checkpoint_lamp_fits"]
    notes_fits = result["notes"]["actual_optimizer_fits"]
    diagnostic_calls = result["notes"]["separate_diagnostic_LP_calls"]
    result["fit_accounting"] = {"gauge_predictor_fits": gauge_fits,
        "notes_predictor_fits": notes_fits, "total_predictor_fits": gauge_fits+notes_fits,
        "separate_diagnostic_LP_calls": diagnostic_calls,
        "total_optimizer_calls_including_diagnostics": gauge_fits+notes_fits+diagnostic_calls,
        "auditor_optimizer_calls": 0}
    result["audit_new_fits"] = 0
    result["private_inputs_opened"] = False
    result["outside808_opened"] = False
    result["input_sha256"] = INPUTS
    result["audit_source_sha256"] = digest(Path(__file__))
    result["checks_passed"] = True
    if args.output:
        if not args.output.resolve().is_relative_to(HERE): raise ValueError("Audit output must remain in v56/audit")
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True)+"\n")
        tsv = args.output.with_suffix(".tsv")
        with tsv.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, list(CHECKS[0]), delimiter="\t")
            writer.writeheader(); writer.writerows(CHECKS)
    print(json.dumps({"partial": args.partial, "gauge_lamp_fits": result["gauge"]["checkpoint_lamp_fits"],
        "notes_optimizer_fits": result["notes"]["actual_optimizer_fits"], "decision_conditions": len(CHECKS),
        "failed_conditions": result["failed_conditions"], "preservation": result["preservation"],
        "checks_passed": True}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
