"""Reaggregate archived S predictions against public Walkure references.

No new model fitting or player-record evaluation. Public outputs contain only
aggregates; chart identities and joined rows can optionally be kept privately.
Run from any directory: python -B v53/coherence/evidence/audit.py --private DIR
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "v53/research"))
from cohort import Cohort  # reconstruct the original family grouping verbatim

AXES = ("NOTES", "TECH", "DELAY", "JACK", "CHORD", "STAMINA", "SCRATCH", "SOF-LAN")
FILES = {
    "layout": "v53/fingering/results/layout_summary.tsv.gz",
    "catalog": "v53/fingering/results/charts-v53s.tsv.gz",
    "public_reference": "v53/risk/results/audit-6238.tsv.gz",
    "old_metrics": "v53/fingering/results/lamp_errors.tsv",
    "player_metrics": "v53/fingering/results/players.tsv",
    "player_pairs": "v53/fingering/results/pairs.tsv",
    "old_family_uncertainty": "v53/fingering/results/uncertainty.tsv",
    "auxiliary_training": "v53/fingering/results/auxiliary.tsv",
    "family_code": "v53/research/cohort.py",
    "family_data_manifest": "v53/recovery/data/SHA256SUMS.txt",
    "family_legacy_title_container": "OpenLR2_SelectRadar_Addon.zip",
    "reference_construction": "v53/risk/audit.py",
    "original_input_code": "v53/tempo/fit_gauge.py",
    "S_training_code": "v53/fingering/training.py",
    "S_player_evaluation_code": "v53/fingering/player_eval.py",
    "S_report_code": "v53/fingering/report_s.py",
    "S_final_gauge": "v53/fingering/gauge_s.hpp",
    "latest_JACK_decision": "v53/jackcalibration/results/decision.json",
    "latest_JACK_integration": "v53/jackcalibration/results/installation.json",
}


def read_tsv(path: Path):
    with (gzip.open(path, "rt", encoding="utf-8-sig") if path.suffix == ".gz" else path.open()) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def cents(value: str) -> int | None:
    if value in ("", "NA"):
        return None
    v = Decimal(value) * 100
    assert v == v.to_integral_value(), value
    return int(v)


def rounded(value):
    return round(float(value), 7)


def summarize(rows, lamp, bootstrap=0):
    selected = [r for r in rows if r["reference_" + lamp] is not None]
    if not selected:
        return {"n": 0, "families": 0, "strict_eligible": 0,
                "strict_fail_n": 0, "strict_fail_rate": None}
    y = np.array([r["reference_" + lamp] for r in selected], dtype=np.int64)
    p = np.array([r["S_" + lamp] for r in selected], dtype=np.int64)
    d = p - y
    e = np.abs(d)
    eligible = y <= 2800
    threshold = np.where(y < 2500, 30, 20)
    failures = eligible & (e >= threshold)
    family, inverse = np.unique([r["family"] for r in selected], return_inverse=True)
    result = {
        "n": len(selected), "families": len(family),
        "reference_min": rounded(y.min() / 100), "reference_max": rounded(y.max() / 100),
        "reference_mean": rounded(y.mean() / 100), "reference_median": rounded(np.median(y) / 100),
        "predicted_mean": rounded(p.mean() / 100), "predicted_median": rounded(np.median(p) / 100),
        "bias": rounded(d.mean() / 100), "mae": rounded(e.mean() / 100),
        "median_absolute_error": rounded(np.median(e) / 100), "p90_absolute_error": rounded(np.quantile(e, .9) / 100),
        "rmse": rounded(np.sqrt(np.mean(e.astype(float) ** 2)) / 100), "max_absolute_error": rounded(e.max() / 100),
        "strict_eligible": int(eligible.sum()), "strict_pass_n": int((eligible & ~failures).sum()),
        "strict_fail_n": int(failures.sum()),
        "strict_fail_rate": rounded(failures.sum() / eligible.sum()) if eligible.any() else None,
        "strict_overestimated_n": int((failures & (d > 0)).sum()),
        "strict_underestimated_n": int((failures & (d < 0)).sum()),
        "absolute_error_ge_0_2_n": int((e >= 20).sum()), "absolute_error_ge_0_3_n": int((e >= 30).sum()),
        "absolute_error_ge_1_n": int((e >= 100).sum()),
        "catalog_final_timed_n": sum(r["catalog_source"] == "timed" for r in selected),
        "catalog_provisional_scratch_tail_n": sum(r["catalog_source"] == "summary" for r in selected),
    }
    if bootstrap and len(family) >= 2:
        # Cluster resampling of original families, not rows, layouts, or players.
        seed = int(hashlib.sha256((lamp + "|" + "|".join(sorted(family))).encode()).hexdigest()[:8], 16)
        rng = np.random.default_rng(seed)
        draws = rng.integers(0, len(family), size=(bootstrap, len(family)))
        n = np.bincount(inverse)
        mae_sum = np.bincount(inverse, weights=e / 100)
        bias_sum = np.bincount(inverse, weights=d / 100)
        eligible_sum = np.bincount(inverse, weights=eligible)
        fail_sum = np.bincount(inverse, weights=failures)
        count = n[draws].sum(axis=1)
        result["family_bootstrap_replicates"] = bootstrap
        result["family_bootstrap_mae_p025_p975"] = [rounded(v) for v in np.quantile(mae_sum[draws].sum(axis=1) / count, [.025, .975])]
        result["family_bootstrap_bias_p025_p975"] = [rounded(v) for v in np.quantile(bias_sum[draws].sum(axis=1) / count, [.025, .975])]
        denom = eligible_sum[draws].sum(axis=1)
        if (denom > 0).any():
            result["family_bootstrap_fail_rate_p025_p975"] = [rounded(v) for v in np.quantile(fail_sum[draws].sum(axis=1)[denom > 0] / denom[denom > 0], [.025, .975])]
    return result


def band_rows(rows, lamp):
    # Explicit interval endpoints avoid conflating 24.xx with the >=25 gate.
    bounds = [(-10**8, 100, "below_1"), (100, 300, "1_to_below_3"), (300, 600, "3_to_below_6"),
              (600, 1500, "6_to_below_15"), (1500, 2400, "15_to_below_24"),
              (2400, 2500, "24_to_below_25"), (2500, 2600, "25_to_below_26"),
              (2600, 2801, "26_through_28"), (2801, 10**8, "above_28")]
    result = {}
    for lo, hi, name in bounds:
        subset = [r for r in rows if r["reference_" + lamp] is not None and lo <= r["reference_" + lamp] < hi]
        result[name] = {"lower_inclusive_cents": lo, "upper_exclusive_cents": hi,
                        **summarize(subset, lamp, 5000)}
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--private", type=Path)
    args = parser.parse_args()
    if args.private and args.private.resolve().is_relative_to(REPO.resolve()):
        parser.error("--private must be outside the public repository")
    layout = read_tsv(REPO / FILES["layout"])
    with gzip.open(REPO / FILES["catalog"], "rt") as f:
        catalog = {r[0]: r for r in csv.reader(f, delimiter="\t")}
    source = {r["md5"]: r for r in read_tsv(REPO / FILES["public_reference"])}
    cohort = Cohort()
    families = dict(zip(cohort.keys, cohort.family))
    splits = dict(zip(cohort.keys, cohort.split))
    rows = []
    for r in layout:
        key = r["md5"]
        current, ref = catalog[key], source[key]
        assert cents(r["S_easy"]) == cents(current[13])
        assert cents(r["S_hard"]) == cents(current[12])
        assert cents(r["reference_easy"]) == cents(ref["walkure_easy"])
        assert cents(r["reference_hard"]) == cents(ref["walkure_hard"])
        radar = list(map(float, current[1:9]))
        rows.append({"md5": key, "title": r["title"], "family": str(families[key]),
                     "development": r["development"] == "1", "family_split": str(splits[key]),
                     "S_easy": cents(r["S_easy"]), "S_hard": cents(r["S_hard"]),
                     "reference_easy": cents(r["reference_easy"]), "reference_hard": cents(r["reference_hard"]),
                     "catalog_source": current[-1], "S_radar_leader": AXES[int(np.argmax(radar))],
                     "oj": int(ref["oj"]) if ref["oj"] else None,
                     "observed_players": int(ref["observed_players"]) if ref["observed_players"] else None,
                     "low_recovery_pct": float(r["low_rec_pct"]), "hard_poor": float(r["hard_poor"]),
                     "layout_spread_pct": (float(r["kb_span_pct"]) + float(r["controller_span_pct"])) / 2})
    assert len(catalog) == len(source) == 6238 and len(rows) == 2835
    outside = [r for r in rows if not r["development"]]
    development = [r for r in rows if r["development"]]
    assert len(outside) == 808 and len(development) == 2027
    assert not {r["family"] for r in outside} & {r["family"] for r in development}
    expected_reference = {g: sum(cents(r["walkure_" + g]) is not None for r in source.values()) for g in ("easy", "hard")}
    assert expected_reference == {g: sum(r["reference_" + g] is not None for r in rows) for g in ("easy", "hard")}
    metrics = {g: summarize(outside, g, 5000) for g in ("easy", "hard")}
    old = {r["lamp"].lower(): r for r in read_tsv(REPO / FILES["old_metrics"]) if r["outside_group"] == "all"}
    for g in ("easy", "hard"):
        assert metrics[g]["n"] == int(old[g]["n"])
        assert metrics[g]["strict_pass_n"] == int(old[g]["S_strict"])
        assert abs(metrics[g]["mae"] - float(old[g]["S_mae"])) < .000006
        assert abs(metrics[g]["p90_absolute_error"] - float(old[g]["S_p90"])) < .000006
    joint = [r for r in outside if r["reference_easy"] is not None and r["reference_hard"] is not None]
    gap = np.array([(r["S_hard"] - r["S_easy"]) - (r["reference_hard"] - r["reference_easy"]) for r in joint]) / 100
    joint_pass = [all(abs(r["S_" + g] - r["reference_" + g]) < (30 if r["reference_" + g] < 2500 else 20) for g in ("easy", "hard")) for r in joint]
    result = {
        "schema": "radar-clear-evidence-audit-1",
        "kind": "reaggregation_of_archived_S_predictions_and_public_references",
        "current_model_applicability": "latest JACK-only change preserves EASY/HARD; this is not a new native re-execution",
        "new_fits": 0, "new_independent_human_evaluations": 0, "new_player_record_evaluations": 0,
        "strict_rule": {"reference_below_25": "absolute displayed error <0.30", "reference_25_through_28": "absolute displayed error <0.20", "reference_above_28": "not specified; not eligible"},
        "counts": {"catalog": 6238, "original_clock_measurements": 2835, "old_summary_only": 3403,
                   "catalog_final_timed": 2640, "catalog_provisional_scratch_tail": 195,
                   "development_charts": 2027, "outside_fitted_families_charts": 808,
                   "public_reference_easy": expected_reference["easy"], "public_reference_hard": expected_reference["hard"],
                   "new_or_untouched_holdout_families": 0},
        "reference_provenance": {
            "name": "Walkure frozen recommendation model",
            "repository": "https://github.com/naktazdim/walkure-offline",
            "commit": "3836d501cd05da8fd8fd4fdc1881b3115399c55b",
            "entries_sha256": "d351121265bb0f726811b85f6c0054cc9199f15de625436648a61a95f943fbb7",
            "mapping_sha256": "9c7fb867cf4b4403a082b1124cbab6b95a0929155e3b7175569747c5725fa737",
            "original_BEST_zip_sha256": "46c151f5536f8c0e2ca2702003e229a712e81bfb3df81bd26e0a7018d08db945",
            "raw_entries_mapping_BEST_available_this_audit": False,
            "source": "frozen public aggregate already in repository; not current live Walkure values",
            "interpretation": "an external record-derived recommendation reference used for S training/selection, not error-free human absolute truth",
        },
        "all_public_reference_descriptive_including_training": {g: summarize(rows, g) for g in ("easy", "hard")},
        "in_sample_development_not_generalization": {g: summarize(development, g) for g in ("easy", "hard")},
        "outside_fitted_families_reused_evaluation": metrics,
        "outside_reference_bands": {g: band_rows(outside, g) for g in ("easy", "hard")},
        "outside_model_leading_axis": {g: {axis: summarize([r for r in outside if r["S_radar_leader"] == axis], g) for axis in AXES} for g in ("easy", "hard")},
        "outside_gauge_context": {g: {
            "low_recovery": summarize([r for r in outside if r["low_recovery_pct"] > 0], g),
            "low_recovery_ge_30_pct": summarize([r for r in outside if r["low_recovery_pct"] >= 30], g),
            "normal_or_excess_recovery": summarize([r for r in outside if r["low_recovery_pct"] == 0], g),
            "hard_poor_above_10": summarize([r for r in outside if r["hard_poor"] > 10], g),
            "observed_players_ge_1000": summarize([r for r in outside if (r["observed_players"] or 0) >= 1000], g),
            "catalog_final_timed": summarize([r for r in outside if r["catalog_source"] == "timed"], g),
            "catalog_provisional_scratch_tail": summarize([r for r in outside if r["catalog_source"] == "summary"], g),
        } for g in ("easy", "hard")},
        "outside_overjoy_groups": {g: {str(level): summarize([r for r in outside if r["oj"] == level], g) for level in range(9)} for g in ("easy", "hard")},
        "paired_easy_hard": {"n": len(joint), "families": len({r["family"] for r in joint}),
                             "gap_mae": rounded(np.abs(gap).mean()), "gap_median_absolute_error": rounded(np.median(np.abs(gap))),
                             "gap_p90_absolute_error": rounded(np.quantile(np.abs(gap), .9)), "gap_bias": rounded(gap.mean()),
                             "both_strict_pass": sum(joint_pass), "either_strict_fail": len(joint) - sum(joint_pass),
                             "both_strict_pass_rate": rounded(np.mean(joint_pass))},
        "verification": {"all_2835_S_values_match_catalog": True, "all_public_reference_values_match_frozen_source": True,
                         "all_6238_public_references_are_in_2835_original_clock_subset": True,
                         "original_258_255_metrics_reproduced": True, "original_family_split_reconstructed": True,
                         "development_outside_family_overlap": 0},
        "limitations": [
            "Outside fitting families were repeatedly inspected and used in final S blend selection; not an untouched test set.",
            "Two-decimal catalog predictions and references are reaggregated; no re-fit, native rerun, or latest external rating refresh.",
            "95% intervals resample existing original families; they do not include reference-model uncertainty, selection bias, or equipment effects.",
            "BEST records, entries and mapping are absent in this workspace. Stored S player metrics can be inspected but not independently recomputed here.",
            "The same historical BEST population informed public references, player abilities and auxiliary targets; it is not an independent new player population.",
            "No option, device, attempt-count, timing-error or miss-location observations exist in the archived aggregate.",
            "Model-leading-axis subgroups are defined by S itself, not independent pattern-role judgments.",
            "No public reference outside fit families exists for OJ8 or recommendation >28; very small groups above26 and at the low HARD end remain weakly supported.",
        ],
        "source_sha256": {name: {"path": path, "sha256": hashlib.sha256((REPO / path).read_bytes()).hexdigest()} for name, path in FILES.items()},
    }
    HERE.joinpath("summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    player_rows = read_tsv(REPO / FILES["player_metrics"])
    pair_rows = [r for r in read_tsv(REPO / FILES["player_pairs"]) if r["shared_ge"] == "100"]
    historical = {"kind": "archived_S_metrics_inspected_not_recomputed", "new_player_evaluations": 0,
                  "probability_metrics": player_rows, "common_player_pair_metrics": pair_rows,
                  "note": "Rows overlap by player/chart; BEST is eventual attained lamp, not first-attempt probability. Reference probabilities and S are evaluated against a shared historical population."}
    HERE.joinpath("historical-player-metrics.json").write_text(json.dumps(historical, ensure_ascii=False, indent=2) + "\n")
    if args.private:
        args.private.mkdir(parents=True, exist_ok=True)
        args.private.joinpath("joined-private.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"counts": result["counts"], "outside": metrics, "paired": result["paired_easy_hard"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
