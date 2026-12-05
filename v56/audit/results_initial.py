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
    return dict(models=grouped, result_files=result_count, checkpoint_lamp_fits=counted_fits,
                ledger_verified=False, independent_raw_metric_recomputation=False,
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
        lock_path = NOTES / (stage+"-lock.json")
        lock = read(lock_path)
        assert result["lock_sha256"] == digest(lock_path)
        for name, expected in lock["source_sha256"].items():
            assert digest(NOTES / name) == expected, name
        if lock["prior_round"]:
            assert digest(NOTES / (lock["prior_round"]+"-evaluation.json")) == lock["prior_round_result_sha256"]
        ledger = read(NOTES / (stage+"-fit-ledger.json"))
        events = ledger["runs"]
        assert len(events) == ledger["actual_fits"] == result["actual_fits"] == lock["planned_fits"]
        expected = {(ridge, fold) for ridge in lock["ridge_values"] for fold in (-1, 0, 1, 2, 3, 4)}
        assert {(e["ridge"], e["held_family_fold"]) for e in events} == expected
        assert len(events) == len(expected)
        for event in events:
            assert event["round"] == stage and event["status"] == "completed"
            assert event["round_lock_sha256"] == digest(lock_path)
            assert datetime.fromisoformat(lock["frozen_utc"]) <= datetime.fromisoformat(event["started_utc"]) <= datetime.fromisoformat(event["completed_utc"])
            assert len(event["model_sha256"]) == 64
            held = event["held_family_fold"]
            assert event["training_families"] == (87 if held < 0 else 87-family_folds[str(held)])
            assert event["training_charts"] == 91 if held < 0 else 0 < event["training_charts"] < 91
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
    return dict(rounds=reports, actual_optimizer_fits=len(all_events),
                OOF_fits=sum(e["held_family_fold"] >= 0 for e in all_events),
                full_fits=sum(e["held_family_fold"] < 0 for e in all_events),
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partial", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = {"schema": "v56-independent-aggregate-audit-1", "partial": args.partial,
              "checked_utc": datetime.now(timezone.utc).isoformat(),
              "gauge": gauge_audit(args.partial), "notes": notes_audit(args.partial),
              "preservation": preservation_audit()}
    result["decision_conditions"] = len(CHECKS)
    result["failed_conditions"] = dict(Counter(row["kind"] for row in CHECKS if not row["passed"]))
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
