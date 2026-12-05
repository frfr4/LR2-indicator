"""Record the first R1/R2 public-source audit without opening private rows."""
from __future__ import annotations

import ast
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
MODEL = REPO / "v57/model"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def main():
    out = HERE / "model-R1-R2-source-review.json"
    if out.exists():
        raise ValueError("Preserve the original pre-fit review")
    baseline = read(HERE / "baseline-manifest.json")
    evidence = read(MODEL / "evidence.json")
    extraction = read(MODEL / "extraction.json")
    roles = read(MODEL / "baseline.json")
    amendment = read(MODEL / "control-baseline-scope-amendment.json")
    physical = amendment["baseline"]
    sources = sorted(p for p in MODEL.iterdir() if p.is_file() and p.suffix in (".py", ".cpp", ".hpp", ".md"))
    for p in sources:
        if p.suffix == ".py":
            ast.parse(p.read_text(), filename=p.name)
    native_checks = {}
    for name, field in (("build.json", "inputs"), ("native-build.json", "sources")):
        files = read(MODEL / name)[field]
        native = {k.removeprefix("native/"): v for k, v in files.items() if k.startswith("native/")}
        assert native == baseline["native_header_sha256"], name
        local = {k.removeprefix("repository/"): v for k, v in files.items() if k.startswith("repository/")}
        assert all(sha(REPO / k) == v for k, v in local.items()), name
        native_checks[name] = {"adopted_header_count": len(native), "all_match_adopted_v54": True,
                              "research_source_count": len(local), "all_research_inputs_match_build": True}
    assert evidence["training91"]["charts"] == 91
    assert evidence["training91"]["families"] == 87
    assert evidence["historical97"]["charts"] == 97
    assert evidence["specialists47"]["charts"] == 47
    assert evidence["historical144_clock_coverage"] == 144
    assert evidence["historical144_unique_families"] == 137
    assert evidence["extra6_training_family_overlap"] == evidence["specialists47_training_family_overlap"] == 0
    assert evidence["new_human_labels"] == evidence["absolute_numeric_radar_targets"] == 0
    assert extraction["clock_charts"] == 2835 and roles["catalogue_denominator"] == 2640
    assert extraction["max_native_basis_reconstruction_error"] <= 1e-9
    assert roles["training91_catalogue"]["all"]["winner_agreement"] == 89
    assert roles["historical97_native_clock"]["all"]["winner_agreement"] == 95
    assert [roles["specialist47_native_clock"][k] for k in ("tied_top1", "top2", "within80")] == [26, 40, 43]
    assert amendment["candidate_fits"] == evidence["candidate_fits"] == roles["candidate_fits"] == 0
    assert amendment["controls_sha256"] == sha(MODEL / "controls.py")
    assert amendment["metrics_sha256"] == sha(MODEL / "metrics.py")
    assert amendment["baseline_self_role_comparison_passed"]
    assert physical["conditions"] == 828 and physical["neutral_guard_conditions"] == 72
    assert physical["speed"]["JACK"]["baseline_raw_drops"] == 12
    assert physical["speed"]["CHORD"]["baseline_raw_drops"] == 0
    assert physical["speed"]["TECH"]["baseline_raw_drops"] == 132
    assert not physical["passed"]
    assert physical["all_native_positive_preservation_is_diagnostic_only"]
    assert physical["failures"] == [{"failures": 12, "gate": "speed_JACK"}]
    assert not list((MODEL / "rounds").glob("*/lock.json"))
    public = ["protocol.md", "evidence.json", "secondary-evidence.json", "build.json", "extraction.json",
              "baseline.json", "baseline-axis-gates.json", "control-baseline.json",
              "control-baseline-scope-amendment.json", "native-build.json"]
    now = datetime.now(timezone.utc)
    review = {
        "schema": "v57-R1-R2-public-source-review-1",
        "reviewed_utc": now.isoformat(),
        "reviewed_kst": now.astimezone(timezone(timedelta(hours=9))).isoformat(),
        "decision": "Cleared for R1 and R2 research fitting after immutable round locks; not product adoption.",
        "source_code_gate_passed": True,
        "authorized_joint_rounds": ["R1", "R2"],
        "joint_fits_per_round": 6,
        "planned_actual_joint_fits": 12,
        "counting_rule": "Five family OOF fits plus one full fit per round; three output axes do not multiply fit count.",
        "source_sha256": {p.name: sha(p) for p in sources},
        "public_baseline_sha256": {name: sha(MODEL / name) for name in public},
        "common_protocol_sha256": sha(REPO / "v57/protocol.md"),
        "common_baseline_sha256": sha(REPO / "v57/baseline.json"),
        "independent_baseline_sha256": sha(HERE / "baseline-manifest.json"),
        "audit_script_sha256": sha(Path(__file__)),
        "native_transitive_sources": native_checks,
        "training_definition_review": {
            "physical_basis": "Existing native JACK2 + CHORD2 + TECH4 terms; no completed-output feature or runtime old-score mixture.",
            "nonnegative_common_coefficients": 8,
            "R1": "Family-weighted six-axis partial-label softmax at fixed 100-point unit.",
            "R2": "R1 plus within-chart explicit primary-secondary pair softplus, equally weighted by active training family.",
            "prior": "0.5 times training-family mean squared three-axis physical function change / 100^2, averaged over the three target axes.",
            "loss_gradient_and_prior_scaling_reviewed": True,
            "rms_gram_family_weights_and_labels_training_only": True,
            "heldout_controls_expanded_panels_catalogue_in_fit": False,
            "initializer": "Deployed physical coefficients",
            "solver": "Nonnegative L-BFGS-B; fixed ftol1e-12, gtol1e-8, maxiter4000, maxls50; no regularization scan.",
            "per_song_exception_or_weight": False,
            "inherited_TOTAL_risk_explicit": True,
            "new_six_motion_event_features_used": False,
            "new_numeric_targets_or_new_human_labels": 0
        },
        "denominators": {
            "training_charts": 91, "training_families": 87, "family_folds": 5,
            "historical_primary_regression": 97, "specialist_registration_regression": 47,
            "expanded_unique_charts": 144, "expanded_unique_families": 137,
            "extra6_training_family_overlap": 0, "specialist47_training_family_overlap": 0,
            "clock_basis": 2835, "whole_catalogue": 2640,
            "physical_conditions": 828, "physical_cases": 23,
            "speed_pairs_per_axis_device_rows": 552,
            "normal_TOTAL_guard_conditions_per_axis": 72,
            "normal_TOTAL_guard_axis_conditions": 216
        },
        "fresh_v54_baselines": {
            "current91_winner": 89, "historical97_winner": 95,
            "specialist47_top1_top2_within80": [26, 40, 43],
            "basis_native_raw_max_error": extraction["max_native_basis_reconstruction_error"],
            "control_basis_native_raw_max_error": physical["native_basis_raw_max_error"],
            "control_basis_display_mismatches": physical["native_basis_cent_mismatches"],
            "JACK_raw_speed_drops_device_rows": 12,
            "JACK_raw_speed_drops_native_unique_pairs": 6,
            "JACK_largest_raw_drop": physical["speed"]["JACK"]["baseline_largest_raw_drop"],
            "CHORD_raw_speed_drops_device_rows": 0,
            "TECH_raw_speed_drops_device_rows": 132,
            "baseline_physical_passed": False,
            "JACK_absolute_no_drop_gate_waived": False
        },
        "required_gates_source_wired": {
            "each_declared_axis_within80_and_shortfall_mean_p90_max": True,
            "explicit_pairs_each_target_axis_and_group": True,
            "individual_previously_passing_roles_and_pairs": True,
            "all_source_bands_and_unknown_groups_kept": True,
            "historical97_and_specialist47_individual_preservation": True,
            "JACK_absolute_raw_and_display_no_drop": True,
            "CHORD_TECH_no_new_or_worsened_same_pair_drop": True,
            "canonical_mechanically_justified_positive_preservation_only": True,
            "normal_TOTAL_each_chart_layout_device_rate_axis_no_increase": True,
            "native_five_other_axes_exact": True,
            "saved_coefficients_and_same_lock_for_all_six_fits": True,
            "optimizer_convergence_required": True,
            "substantive_tolerance_zero_numeric_epsilon_1e_minus9": True
        },
        "prefit_corrections": [
            "Unique 91/97/47 chart assertions added without changing input evidence.",
            "Each declared axis shortfall and target-axis explicit-pair summaries connected to actual rejection gates.",
            "Legacy strong-set subset condition remains diagnostic; an unmentioned axis is not a new negative label.",
            "All old positive raw outputs remain diagnostic; only predeclared canonical motion positives are preserved as physical positives. A spurious singleton-induced JACK may become zero.",
            "Baseline dictionary shadowing in new metric loops fixed before fitting; baseline-self comparison returns a dictionary and passes.",
            "Masked-softmax derivative uses an algebraically equivalent expression avoiding nonselected exponential overflow.",
            "Inherited JACK failure is retained. Only the assertion that the baseline must pass every new physical fixture was removed.",
            "Native replay explicitly distinguishes 2835 stored-basis calculations from 7 decoded originals x 6 layouts x 3 rates (126 native conditions); it does not claim whole-catalogue BMS decoding."
        ],
        "limits": [
            "Public manifests report zero fits and researchers confirmed no fitting; this auditor did not read the private fit ledger.",
            "TECH has one explicit primary; fold0 training has zero TECH primary. Repeated historical data are development regression, not independent player accuracy.",
            "All layout/device repetitions share source families. Native v54 scores are shared across devices; duplicate rows do not create independent evidence.",
            "One of 2640 clock SCRATCH values differs from the product catalogue; it is outside all 91/97/47 role panels. The original catalogue and five protected axes remain unchanged.",
            "STAMINA and SOF-LAN for the extra10 use archived S values; no whole-BMS reconstruction claim.",
            "The initial828 controls contain no LN-bearing case. No unsupported LN difficulty conclusion or new LN target is permitted.",
            "Final saved-model/OOF replay, timing/lock checks and original-v54 native integration remain post-fit requirements. A native wrapper alone is not deployment.",
            "R1/R2 retain a known JACK raw-speed defect; improved relative-role counts cannot waive that adoption failure."
        ],
        "auditor_actions": {"new_fits": 0, "private_labels_or_models_opened": False,
                            "original_BMS_opened": False, "outside808_opened": False,
                            "product_edits": 0, "Windows_builds": 0}
    }
    out.write_text(json.dumps(review, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"review": out.relative_to(REPO).as_posix(), "sha256": sha(out),
                      "cleared_for_joint_fits": 12, "source_files": len(sources),
                      "baseline_JACK_raw_drop_conditions_retained": 12}))


if __name__ == "__main__":
    main()
