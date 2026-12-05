"""Audit public aggregate decisions and fit ledgers without private targets.

The numerical metrics are researchers' published aggregates, not a second
accuracy evaluation. This script independently applies their frozen inequalities
to every reported metric and checks denominators, accounting, and source hashes.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
import math
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
GAUGE = HERE.parent / "gauge"
NOTES = HERE.parent / "notes"
INPUTS = {}
CHECKS = []


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    INPUTS[str(path.relative_to(REPO))] = digest(path)
    obj = json.loads(path.read_text(), parse_constant=lambda s: (_ for _ in ()).throw(ValueError(s)))

    def finite(value):
        if isinstance(value, float):
            assert math.isfinite(value)
        elif isinstance(value, list):
            for item in value:
                finite(item)
        elif isinstance(value, dict):
            for item in value.values():
                finite(item)
    finite(obj)
    return obj


def check(kind, model, split, group, metric, baseline, candidate, direction):
    passed = candidate <= baseline + 1e-9 if direction == "no_increase" else candidate >= baseline
    CHECKS.append(dict(kind=kind, model=model, split=split, group=group, metric=metric,
                       baseline=baseline, candidate=candidate, delta=candidate-baseline,
                       direction=direction, passed=passed))
    return passed


def gauge_audit():
    protocol = load(GAUGE / "protocol.json")
    adaptive = load(GAUGE / "adaptive-protocol.json")
    for frozen in (protocol, adaptive):
        for name, expected in frozen["source_sha256"].items():
            assert digest(GAUGE / name) == expected, name
    execution = load(GAUGE / "execution.json")
    ledger_path = GAUGE / "fit-ledger.tsv"
    assert digest(ledger_path) == execution["ledger_sha256"]
    INPUTS[str(ledger_path.relative_to(REPO))] = digest(ledger_path)
    ledger = list(csv.DictReader(io.StringIO(ledger_path.read_text()), delimiter="\t"))
    assert len(ledger) == execution["actual_lamp_fits"] == 170
    identity = [(r["checkpoint"], r["fold"], r["gauge"], r["role"]) for r in ledger]
    assert len(set(identity)) == len(identity)
    roles = dict(Counter(r["role"] for r in ledger))
    assert roles == execution["by_role"] == dict(candidate=100, S_reproduction=20, R_reproduction=50)
    phases = {phase: dict(Counter(r["role"] for r in ledger if r["phase"] == phase))
              for phase in ("initial_four", "adaptive_fifth")}
    assert phases == execution["by_phase"]
    assert sum(phases["initial_four"].values()) == execution["actual_initial_lamp_fits"] == 130
    assert sum(phases["adaptive_fifth"].values()) == execution["actual_adaptive_lamp_fits"] == 40
    candidates = ("MARGIN", "MOTION_COST", "RECOVERY_LINK", "MARGIN_LINK", "MOTION_SUPPORTED")
    expected_cells = {(str(s), str(f), g) for s in range(2) for f in range(5) for g in ("easy", "hard")}
    for model in candidates:
        events = [r for r in ledger if r["model"] == model and r["role"] == "candidate"]
        assert len(events) == 20
        assert {(r["split"], r["fold"], r["gauge"]) for r in events} == expected_cells
        cutoff = adaptive["locked_utc"] if model == "MOTION_SUPPORTED" else protocol["amended_utc"]
        assert all(r["completed_utc"] > cutoff for r in events)
    for run in execution["completed_runs"]:
        events = [r for r in ledger if r["checkpoint"] == run["checkpoint"]]
        assert dict(Counter(r["role"] for r in events)) == run["completed_lamp_fits"]
        assert digest(GAUGE / "results" / f'{run["model"]}_split{run["split"]}.json') == run["result_sha256"]
    assert all(execution[key] == 0 for key in ("outside808_accuracy_evaluations", "new_BEST_accuracy_evaluations",
                                               "new_native_candidate_adoptions", "windows_builds"))

    reports = []
    denominator_groups = 0
    for model in candidates:
        result = load(GAUGE / "results" / f"{model}_comparison.json")
        assert result["protocol_sha256"] == digest(GAUGE / "protocol.json")
        assert result["evaluation_sha256"] == digest(GAUGE / "evaluation.py")
        assert (result["development_charts"], result["development_families"]) == (2023, 1394)
        assert result["new_fits_in_analysis"] == 0 and not result["outside808_opened"]
        assert not result["product_coefficients_changed"]
        split_reports = {}
        for split, item in result["splits"].items():
            baseline, candidate = item["baseline"], item["candidate"]
            assert item["baseline_refit_exact"]
            assert item["candidate_report_sha256"] == digest(GAUGE / "results" / f"{model}_split{split}.json")
            statuses = {}
            for lamp in ("easy", "hard", "gap"):
                frozen = protocol["frozen_denominators"][split][lamp]
                assert set(frozen) == set(baseline[lamp]) == set(candidate[lamp])
                for group, denominator in frozen.items():
                    b, a = baseline[lamp][group], candidate[lamp][group]
                    for metric in ("n", "families"):
                        assert a[metric] == b[metric] == denominator[metric]
                    assert a["verified"] == b["verified"] == bool(denominator["n"])
                    denominator_groups += 1
                    if not b["verified"] or group == "baseline_exact":
                        continue
                    metrics = ("mae",) if group.startswith("baseline_") else ("mae", "p90", "maximum")
                    for metric in metrics:
                        key = f"{lamp}/{group}/{metric}"
                        statuses[key] = check("gauge", model, split, lamp+"/"+group, metric,
                                              b[metric], a[metric], "no_increase")
                    if lamp != "gap":
                        assert a["strict_eligible"] == b["strict_eligible"]
                        key = f"{lamp}/{group}/strict_hits"
                        statuses[key] = check("gauge", model, split, lamp+"/"+group, "strict_hits",
                                              b["strict_hits"], a["strict_hits"], "no_decrease")
            assert candidate["both_strict"]["n"] == baseline["both_strict"]["n"]
            statuses["both_strict/hits"] = check("gauge", model, split, "both_strict", "hits",
                                                  baseline["both_strict"]["hits"], candidate["both_strict"]["hits"], "no_decrease")
            failures = {key for key, value in statuses.items() if not value}
            assert statuses == item["gate"]["checks"]
            assert failures == set(item["gate"]["failures"])
            assert all(statuses.values()) == item["gate"]["passed"]
            split_reports[split] = dict(checks=len(statuses), failures=len(failures), passed=not failures,
                                         maximum_individual_error_increase_reported=item["maximum_individual_absolute_error_increase"],
                                         strict_hits={k:candidate[k]["all"]["strict_hits"] for k in ("easy","hard")},
                                         paired_strict_hits=candidate["both_strict"]["hits"])
        for lamp in ("easy", "hard", "gap"):
            for key, side in (("mean_mae", "candidate"), ("baseline_mean_mae", "baseline")):
                mean = sum(result["splits"][s][side][lamp]["all"]["mae"] for s in ("0", "1")) / 2
                assert abs(mean - result[key][lamp]) <= 1e-14
        passed = all(x["passed"] for x in split_reports.values())
        assert passed == result["development_gate_passed"] == False
        assert result["decision"] == "rejected_keep_v54_S_gauge"
        reports.append(dict(model=model, splits=split_reports, mean_mae=result["mean_mae"],
                            baseline_mean_mae=result["baseline_mean_mae"], accepted=False))
    return dict(actual_lamp_fits=len(ledger), by_role=roles, by_phase=phases,
                frozen_denominator_groups_checked=denominator_groups, candidates=reports,
                independent_raw_metric_recomputation=False, outside808_opened=False,
                adaptive_fifth_scope="Development-driven adaptive candidate, not a new independent confirmation")


def notes_audit():
    protocol = load(NOTES / "protocol.json")
    training_lock = load(NOTES / "training-lock.json")
    assert digest(NOTES / "train_executed.py") == training_lock["train_code_sha256"]
    assert digest(NOTES / "protocol.json") == training_lock["protocol_sha256"]
    ledger = load(NOTES / "fit-ledger.json")
    runs = ledger["runs"]
    assert len(runs) == ledger["actual_fits"] == 72
    assert ledger["training_lock"] == training_lock
    assert all(r["status"] == "completed" for r in runs)
    cells = {(r["round"], r["ridge"], r["held_family_fold"]) for r in runs}
    expected = {(f"R{i}", ridge, held) for i in range(1, 5) for ridge in (.001, .01, .1) for held in (-1, 0, 1, 2, 3, 4)}
    assert len(cells) == len(runs) and cells == expected
    assert sum(r["held_family_fold"] >= 0 for r in runs) == ledger["OOF_fits"] == 60
    assert sum(r["held_family_fold"] < 0 for r in runs) == ledger["whole_regression_fits"] == 12
    base = load(NOTES / "baseline-role-regression.json")["groups"]
    summary = load(NOTES / "training-summary.json")
    reports = []
    overlap_consistency_checks = []
    for i in range(1, 5):
        result = load(NOTES / f"R{i}-training.json")
        assert result["actual_fits"] == 18 and result["accepted"] is False
        assert result["new_human_evaluations"] == 0
        for setting in result["settings"]:
            direct, oof = setting["historical_direct"], setting["family_OOF_development"]
            assert set(direct) == set(oof) == set(base)
            failures = []
            for group, b in base.items():
                a, held = direct[group], oof[group]
                for denominator in ("charts", "families"):
                    assert b[denominator] == a[denominator] == held[denominator]
                if not b["charts"]:
                    assert a["status"] == held["status"] == "unvalidated_empty_stratum"
                    continue
                for metric in ("winner_agreement", "all_declared_primary_within80", "normalized_order_regret_mean",
                               "normalized_order_regret_p90", "normalized_order_regret_max"):
                    direction = "no_increase" if metric.startswith("normalized_") else "no_decrease"
                    passed = check("notes_historical_regression", setting["key"], "all_91_fit", group, metric,
                                   b[metric], a[metric], direction)
                    if not passed:
                        failures.append(dict(group=group, metric=metric, baseline=b[metric], candidate=a[metric]))
            stored_metrics = [f for f in setting["historical_gate_failures"] if "group" in f]
            assert failures == stored_metrics
            overlap = [f for f in setting["historical_gate_failures"] if "gate" in f]
            assert len(overlap) == 1 and overlap[0]["gate"] == "no_new_historical_failures"
            new_failures = overlap[0]["count"]
            n, old_hits, new_hits = base["all"]["charts"], base["all"]["winner_agreement"], direct["all"]["winner_agreement"]
            assert max(0, old_hits-new_hits) <= new_failures <= min(old_hits, n-new_hits)
            overlap_consistency_checks.append(dict(model=setting["key"], published_new_failures=new_failures,
                                                  consistency_bounds=[max(0,old_hits-new_hits),min(old_hits,n-new_hits)],
                                                  row_level_recomputation=False))
        def rank(setting):
            metrics = setting["family_OOF_development"]["all"]
            return (-metrics["winner_agreement"], metrics["normalized_order_regret_mean"], setting["features"],
                    protocol["fit_design"]["ridges"].index(setting["ridge"]))
        selected = min(result["settings"], key=rank)
        assert selected["key"] == result["selected"] == summary["selected"][i-1]
        assert result["selected_historical_gate_failures"] == selected["historical_gate_failures"]
        assert len(result["selected_historical_gate_failures"]) == summary["historical_gate_failures"][i-1]
        catalog = result["full_timed_catalogue"]
        assert catalog["charts"] == 2640
        assert sum(catalog[k] for k in ("notes_decreased", "notes_increased", "notes_unchanged")) == 2640
        assert catalog["other_seven_axes_max_change"] == 0
        reports.append(dict(round=f"R{i}", selected=selected["key"], accepted=False,
                            historical_direct=selected["historical_direct"]["all"],
                            family_OOF_development=selected["family_OOF_development"]["all"],
                            published_failure_conditions=len(selected["historical_gate_failures"]),
                            catalogue_other_axes="Copied unchanged reference columns; not a new native candidate integration"))
    assert not summary["product_changed"] and not summary["independent_accuracy_claim"]
    assert summary["new_human_evaluations"] == summary["new_absolute_NOTES_targets"] == 0
    return dict(actual_optimizer_solves=72, OOF_solves=60, whole_cohort_solves=12,
                selected_rounds=reports, all_12_settings_aggregate_gates_checked=True,
                overlap_count_consistency=overlap_consistency_checks,
                overlap_scope="Individual identities remain private. Published new-failure counts were bounded by aggregate hit totals; their row intersections were not recomputed.",
                historical_exposure="91 prior evaluation exposures; individual past-fit membership and device/layout/rate/judge unknown for all 91",
                baseline_direct_winner_agreement=89, baseline_is_independent_OOF=False,
                initial_source_band_unknown_omitted=True)


def supplemental_audit():
    manifest = load(NOTES / "manifest.json")
    for name, expected in manifest["public_files_sha256"].items():
        assert digest(NOTES / name) == expected, name
    assert manifest["counting"]["optimizer_solves"] == 72
    assert manifest["counting"]["native_candidate_integration_runs"] == 0
    assert manifest["additional_fits_for_validation"] == 0
    assert not manifest["product_files_modified_by_this_task"]
    validation = load(NOTES / "validation.json")
    for key, name in (("executed_source_sha256", "train_executed.py"),
                      ("checked_entrypoint_sha256", "train.py"),
                      ("contract_code_sha256", "contracts.py"), ("audit_code_sha256", "evaluate.py")):
        assert validation[key] == digest(NOTES / name)
    assert validation["additional_fits"] == 0
    assert validation["fit_calls"] == 72 and validation["settings_checked"] == 12
    assert validation["direct_raw_replay_maximum_absolute_difference"] == 0
    assert validation["catalogue_raw_replay_maximum_absolute_difference"] == 0
    assert validation["direct_and_catalogue_display_replay_exact"]
    assert validation["known_original_group_metrics_reproduced_exactly"]
    assert validation["all_checked_arrays_finite"] and validation["family_folds_disjoint"]
    assert validation["role_identity_order_exact"] == 91
    assert validation["catalogue_identity_order_exact"] == 2640
    assert not validation["product_sources_changed"]
    unknown = validation["unknown_source_band"]
    assert unknown["charts"] == 18 and unknown["in_original_all_group_and_fits"]
    assert unknown["missing_only_from_original_group_report"] and unknown["models_predictions_selection_unchanged"]
    summary = load(NOTES / "evaluation-summary.json")
    recovery = load(NOTES / "recovery-evaluation.json")
    recovery_protocol = load(NOTES / "recovery-protocol.json")
    recovery_extraction = load(NOTES / "recovery-extraction.json")
    assert recovery_extraction["source_protocol_sha256"] == digest(NOTES / "recovery-protocol.json")
    assert recovery_protocol["frozen_features_sha256"] == digest(NOTES / "features.hpp")
    assert recovery_protocol["test_code_sha256"] == digest(NOTES / "recovery.cpp")
    assert recovery_protocol["new_fits"] == 0
    assert (recovery["device_feature_comparisons"], recovery["native_baseline_comparisons"],
            recovery["native_helper_evaluations"]) == (288, 144, 216)
    positive_native = sum(v["positive"] for v in recovery["baseline_by_actual_rest_seconds"].values())
    assert positive_native == 114
    assert sum(v["unique_native_pairs"] for v in recovery["baseline_by_actual_rest_seconds"].values()) == 144
    rounds = []
    for i in range(1, 5):
        result = load(NOTES / f"R{i}-evaluation.json")
        original = load(NOTES / f"R{i}-training.json")
        selected = next(s for s in original["settings"] if s["key"] == original["selected"])
        assert result["selected"] == original["selected"]
        for key in ("historical_direct", "family_OOF_development"):
            assert {k:v for k,v in result[key].items() if k != "source_band_unknown"} == selected[key]
        a, b = result["historical_direct"]["source_band_unknown"], unknown["baseline"]
        assert a["charts"] == b["charts"] == 18 and a["families"] == b["families"] == 18
        failures = []
        for metric in ("winner_agreement", "all_declared_primary_within80", "normalized_order_regret_mean",
                       "normalized_order_regret_p90", "normalized_order_regret_max"):
            direction = "no_increase" if metric.startswith("normalized_") else "no_decrease"
            if not check("notes_unknown_band", result["selected"], "all_91_fit", "source_band_unknown", metric,
                         b[metric], a[metric], direction):
                failures.append(dict(group="source_band_unknown", metric=metric, baseline=b[metric], candidate=a[metric]))
        assert failures == result["unknown_stratum_gate_failures"]
        assert result["historical_gate_failures_including_unknown"] == selected["historical_gate_failures"] + failures
        old_failures = result["new_failures_among_baseline_89_matches"]
        fixed = result["formerly_failed_now_fixed"]
        assert 0 <= fixed <= 2
        assert 89 - old_failures + fixed == result["historical_direct"]["all"]["winner_agreement"]
        check("notes_historical_overlap", result["selected"], "all_91_fit", "previously_matched_89",
              "published_new_failures", 0, old_failures, "no_increase")
        physical = result["physical_matrix"]
        assert physical["conditions"] == 1008
        assert physical["pure_zero"]["conditions"] == 180
        assert physical["canonical_positive"]["conditions"] == 108
        assert physical["scratch_only_addition"]["pairs"] == 36
        assert physical["separate_pure_suffix"]["pairs"] == 72
        statuses = []
        for group, field in (("pure_zero", "nonzero"), ("canonical_positive", "not_positive"),
                             ("scratch_only_addition", "raw_changes_over_epsilon"),
                             ("separate_pure_suffix", "raw_changes_over_epsilon"),
                             ("notes_speed_raw", "new_inversions_vs_v54"),
                             ("notes_speed_display", "new_inversions_vs_v54")):
            statuses.append(check("notes_physical", result["selected"], "frozen_matrix", group, field,
                                  0, physical[group][field], "no_increase"))
        for group in ("notes_speed_raw", "notes_speed_display"):
            assert physical[group]["adjacent_condition_pairs"] == 672
        assert all(statuses) == physical["measured_motion_gates_passed"] == True
        prior = result["prior_hand_recovery"]
        assert prior["conditions"] == 288 and prior["baseline_positive_conditions"] == positive_native * 2
        assert sum(r["conditions"] for r in prior["by_actual_rest_seconds"].values()) == 288
        lost = sum(r["lost_positive_prior_response"] for r in prior["by_actual_rest_seconds"].values())
        assert lost == prior["positive_baseline_but_candidate_nonpositive"]
        passed = check("notes_prior_recovery", result["selected"], "postfit_diagnosis", "prior_positive_228",
                       "lost_positive_conditions", 0, lost, "no_increase")
        assert passed == prior["physical_prior_recovery_gate_passed"] == False
        assert not result["accepted"]
        row = summary["round_results"][i-1]
        assert row["lost_prior_positive_conditions"] == lost
        assert row["all_gate_failure_entries"] == len(result["historical_gate_failures_including_unknown"])
        assert row["unknown_gate_failure_entries"] == len(failures)
        assert row["new_historical_failures"] == old_failures
        rounds.append(dict(round=f"R{i}", unknown_band_failures=len(failures),
                           all_historical_failures_including_unknown=row["all_gate_failure_entries"],
                           new_failures_among_old_matches=old_failures, formerly_failed_now_fixed=fixed,
                           physical_matrix_passed=True, prior_positive_conditions_lost=lost,
                           recovery_gate_passed=False, accepted=False))
    training = load(GAUGE / "training-check.json")
    assert training["source_sha256"] == digest(GAUGE / "check_training.py")
    assert training["models"] == sum(r["lamp_models"] for r in training["completed_runs"]) == 120
    for item in training["completed_runs"]:
        assert item["mean_scale_centers_training_only_exact"]
        assert item["report_sha256"] == digest(GAUGE / "results" / f'{item["model"]}_split{item["split"]}.json')
    assert training["new_fits"] == 0 and not training["outside808_opened"]
    native = load(GAUGE / "baseline-native.json")
    assert native["S_vs_final_v54_gauge_fields_exact"] and native["originals"] == 10
    assert native["archive_to_original_display_values_different"] == 0
    crosscheck = load(HERE.parent / "notes-input-crosscheck.json")
    assert crosscheck["code_sha256"] == digest(HERE.parent / "check_note_inputs.py")
    assert crosscheck["original_checksums_verified"] == 8
    assert crosscheck["clock_and_catalogue_comparable_charts"] == 5
    assert crosscheck["representatives_missing_from_historical_clock_archive"] == 3
    assert crosscheck["feature_values_compared"] == 600
    assert crosscheck["unique_native_to_catalogue_chart_axis_pairs"] == 40
    assert crosscheck["clock_to_original_features_exact"] and crosscheck["native_to_catalogue_display_exact"]
    assert not crosscheck["product_integration_performed"] and crosscheck["new_fits"] == 0
    return dict(notes_rounds=rounds, notes_postfit_source_hashes_verified=True,
                notes_final_manifest_sha256=digest(NOTES / "manifest.json"),
                notes_manifest_public_files_checked=len(manifest["public_files_sha256"]),
                notes_preserved_models_replayed_without_fits=True,
                notes_OOF_replay_scope=validation["OOF_scope"],
                postfit_negative_gauge_contract_correction=validation["audit_implementation_correction"],
                gauge_training_component_models=120, gauge_R_centers_reaudited=False,
                gauge_baseline_native_scope=native["scope"],
                gauge_archive_raw_difference=native["archive_to_original_gauge_maximum_absolute_difference"],
                representative_crosscheck_scope=dict(originals=8, shared_with_archive_and_catalogue=5,
                                                     fresh_only=3, feature_values=600, unique_native_display_values=40),
                native_candidate_integration_performed=False, new_fits=0,
                independent_private_array_verification=False)


def main():
    gauge = gauge_audit()
    notes = notes_audit()
    supplemental = supplemental_audit()
    baseline = load(HERE / "baseline-manifest.json")
    unchanged = {name: digest(REPO / name) == expected for name, expected in baseline["product_source_sha256"].items()}
    assert all(unchanged.values())
    workflow = load(HERE / "workflow-check.json")
    workflow_files = sorted((REPO / ".github/workflows").glob("*.yml")) + sorted((REPO / ".github/workflows").glob("*.yaml"))
    assert {str(p.relative_to(REPO)) for p in workflow_files} == {r["path"] for r in workflow["workflows"]}
    assert all(digest(REPO / r["path"]) == r["sha256"] for r in workflow["workflows"])
    assert workflow["workflows_checked"] == 45
    assert not workflow["matching_push_workflows"] and not workflow["uncertain_push_workflows"]
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(CHECKS[0]), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(CHECKS)
    table = HERE / "gate-comparisons.tsv"
    table.write_text(stream.getvalue())
    report = dict(schema="v55-independent-public-results-audit-1", passed=True,
                  meaning_of_pass="Audit consistency passed; all candidate development adoption gates failed.",
                  audit_code_sha256=digest(Path(__file__)), inputs_sha256=INPUTS,
                  gauge=gauge, notes=notes, supplemental=supplemental, comparison_rows=len(CHECKS),
                  check_counts={kind:dict(total=sum(r["kind"]==kind for r in CHECKS),
                                         failed=sum(r["kind"]==kind and not r["passed"] for r in CHECKS))
                                for kind in sorted({r["kind"] for r in CHECKS})},
                  gate_comparisons_sha256=digest(table), product_files_checked=len(unchanged),
                  all_frozen_product_file_hashes_unchanged=True,
                  product_source_hashes=baseline["product_source_sha256"],
                  runtime_cache=baseline["runtime"],
                  unchanged_workflows=45, matching_research_push_workflows=0,
                  private_targets_read=False, private_prediction_arrays_read=False,
                  outside808_read=False, new_fits_in_audit=0, windows_builds_in_audit=0)
    (HERE / "results-audit.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)+"\n")
    print(json.dumps(dict(passed=True, comparison_rows=len(CHECKS), counts=report["check_counts"],
                         gauge_fits=170, notes_fits=72, product_files_unchanged=len(unchanged))))


if __name__ == "__main__":
    main()
