"""Freeze public v54 release and cohort metadata for the v55 independent audit.

Only the explicit repository paths below, Git objects for product sources, and
workflow YAMLs are read. No private NPZ, BEST record, original chart, individual
target, sealed-outside file, new candidate prediction, or model is opened.
"""
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

from workflows import audit as workflow_audit, BRANCH

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CHECKPOINT = "adc7813da9da20f7093082669356e5b90628e61f"
RELEASE_SOURCE = "887dbc5cdfb09ecb27e23adefd4224066f28022e"
PRODUCT_PATHS = ["v54/install.py", "v54/notes/notes_display.hpp", "v54/notes/native.patch",
                 "v54/results/charts-v54.tsv.gz", "v54/results/catalog-manifest.json",
                 "v53/jackcalibration/install.py", "v53/jackcalibration/native.patch",
                 "v53/jackcalibration/recovery_pressure.hpp", "v53/fingering"]
PUBLIC_SOURCES = [
    "AGENTS.md", "v54/후속작업방식.md", "v54/README.md", "v55/protocol.md",
    "v54/builds/results/windows-release.json", "v54/results/catalog-manifest.json",
    "v54/results/catalog-verification.json", "v54/gauge/corrected-inputs.json",
    "v54/gauge/corrected-auxiliary.json", "v54/gauge/corrected-protocol.json",
    "v54/gauge/family-confirmation.json", "v54/gauge/execution.json",
    "v54/gauge/README.md", "v54/gauge/train_corrected.py", "v54/gauge/corrected_inputs.py",
    "v54/gauge/export_corrected_auxiliary.py", "v53/gaugefit/train.py",
    "v53/notesroles/protocol.md", "v53/notesroles/README.md", "v54/notes/outliers/README.md",
]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=REPO)


def read_json(name):
    if name not in PUBLIC_SOURCES:
        raise ValueError("JSON path is outside the public audit allowlist")
    return json.loads((REPO / name).read_bytes())


def freeze():
    release = read_json("v54/builds/results/windows-release.json")
    catalog = read_json("v54/results/catalog-manifest.json")
    replay = read_json("v54/results/catalog-verification.json")
    cohort = read_json("v54/gauge/corrected-inputs.json")
    auxiliary = read_json("v54/gauge/corrected-auxiliary.json")
    execution = read_json("v54/gauge/execution.json")
    assert release["source_commit"] == RELEASE_SOURCE and release["source_worktree_dirty"] is False
    assert catalog["cache_table"] == release["cache_table"] == "radar_v54_da2f46ca2ac806fe_chart"
    assert release["catalog_rows"] == catalog["rows"] == 2640
    assert release["catalog_tsv_sha256"] == catalog["tsv_sha256"]
    assert catalog["source_counts"] == {"timed": 2640}
    packed = (REPO / "v54/results/charts-v54.tsv.gz").read_bytes()
    table = gzip.decompress(packed)
    assert sha(packed) == catalog["gzip_sha256"] and sha(table) == catalog["tsv_sha256"]
    rows = [line.split(b"\t") for line in table.splitlines()]
    assert len(rows) == 2640 and all(len(row) == 15 and row[-1] == b"timed" for row in rows)
    assert len({row[0] for row in rows}) == 2640
    assert cohort["development_charts"] == 2023 and cohort["development_families"] == 1394
    assert cohort["reference_targets"] == [987, 977]
    assert cohort["historical_outside_charts"] == 808 and cohort["quarantined_development_charts"] == 4
    assert cohort["outside_targets_opened"] is False and cohort["outside_denominator_expanded"] is False
    assert auxiliary["cohort_sha256"] == cohort["development_sha256"]
    assert auxiliary["auxiliary_fold_sets"] == 10
    assert replay["clock_charts"] == 2023 + 808 + 4 == 2835

    spec = importlib.util.spec_from_file_location("v55_audit_v54_installer", REPO / "v54/install.py")
    installer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(installer)
    descriptor = installer.describe()  # Pure source fingerprint; install() is never called.
    assert descriptor["cache_table"] == catalog["cache_table"]
    assert descriptor["gauge_model"] == "unchanged S"
    paths = [name.decode("utf-8") for name in
             git("ls-tree", "-r", "-z", "--name-only", RELEASE_SOURCE, "--", *PRODUCT_PATHS).split(b"\0") if name]
    product_hashes = {}
    for name in paths:
        original = git("show", RELEASE_SOURCE + ":" + name)
        current = (REPO / name).read_bytes()
        assert current == original, "Product source changed since released v54: " + name
        product_hashes[name] = sha(current)
    workflows = workflow_audit()
    assert workflows["workflows_checked"] == 45
    assert not workflows["matching_push_workflows"] and not workflows["uncertain_push_workflows"]
    (HERE / "workflow-check.json").write_text(json.dumps(workflows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    now = datetime.now(timezone.utc)
    record = {
        "schema": "v55-independent-baseline-manifest-1",
        "audit_code_sha256": {name: sha((HERE / name).read_bytes()) for name in ("baseline.py", "workflows.py")},
        "frozen_at_utc": now.isoformat(timespec="seconds"),
        "frozen_at_kst": now.astimezone(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M:%S KST"),
        "research_branch": BRANCH,
        "observed_branch": git("branch", "--show-current").decode().strip(),
        "observed_head": git("rev-parse", "HEAD").decode().strip(),
        "post_release_checkpoint": CHECKPOINT,
        "release": {key: release[key] for key in
                    ("source_commit", "source_worktree_dirty", "release_tag", "run_url", "cache_table",
                     "catalog_file", "catalog_rows", "catalog_tsv_sha256", "catalog_gzip_sha256",
                     "zip_name", "zip_sha256", "zip_bytes", "binaries",
                     "windows_build_and_native_checks_completed", "game_ui_executed", "game_played")},
        "release_scope": "Release source is 887dbc5; adc7813 is later documentation/trigger cleanup. Product source bytes remain identical.",
        "archive_verification_scope": "ZIP and executable hashes are taken from the committed Windows release record; this audit does not reopen or rebuild the release ZIP.",
        "runtime": {key: descriptor[key] for key in ("version", "cache_table", "catalog_file", "catalog_policy", "gauge_model")},
        "product_files_equal_released_source": True,
        "product_source_sha256": product_hashes,
        "catalog": {**catalog, "public_gzip_and_tsv_hashes_checked": True,
                    "row_shape_timed_and_unique_count_checked": True,
                    "label_role": "Computed runtime predictions; never human truth or fresh labels"},
        "populations": {
            "historical_catalog": {"rows": 6238, "timed": 2640, "summary": 3598},
            "clock_available": {"charts": 2835, "timed_export": 2640,
                                "existing_summary_with_clocks_excluded_from_export": 195},
            "corrected_development": {"charts": 2023, "families": 1394,
                                      "reference_easy": 987, "reference_hard": 977,
                                      "reference_gap": "Only the fixed intersection with both lamp references; protocol must record its count",
                                      "development_sha256": cohort["development_sha256"],
                                      "prepared_sha256": cohort["prepared_sha256"],
                                      "confirmed_crosswalk_sha256": cohort["confirmed_crosswalk_sha256"],
                                      "fold_rule": cohort["fold_rule"]},
            "historical_outside": {"charts": 808, "targets_opened_by_auditor": False,
                                   "status": "Historically evaluated comparison cohort, not a new untouched test set",
                                   "not_for_v55_candidate_selection": True},
            "quarantined_development": {"charts": 4, "added_to_outside_denominator": False},
            "validation_level": "Cohort counts and fingerprints are verified against public manifests and loader source; private cohort bytes/targets are not opened by this audit",
        },
        "label_and_record_roles": {
            "public_clear_references": "Observed external EASY/HARD references with missing-value masks, not radar labels or arbitrary table-grade targets",
            "BEST": "Private observed play records may construct development-training-fold auxiliary targets; not a new BEST accuracy evaluation and not evidence for unknown device/layout",
            "auxiliary": {"fold_sets": 10, "training_only": True,
                          "held_out_and_protected_family_targets_missing": True,
                          "public_reference_rows_not_overwritten": True,
                          "evidence_manifest": "v54/gauge/corrected-auxiliary.json"},
            "specialist_registration": "Weak positive/source-contrast evidence. Unregistered and unmentioned roles remain unknown; coexistence is allowed.",
            "old_18_phrase_review": {"charts": 18, "reviewer_kind": "AI analyst",
                                    "scope": "Dense-selected 32-onset diagnostic phrase per family",
                                    "human_play_labels": False, "private_original_review_reopened_by_auditor": False},
            "v54_large_change_fixture": {"charts": 6, "post_selection_by_score_delta": True,
                                         "human_error_labels": False, "automatic_v55_representatives": False},
            "original_timing_and_synthetic_controls": "Physical explanatory observations and regression controls; not independent human absolute difficulty labels",
        },
        "comparison_boundaries": {
            "primary_development_comparison": "Candidate and reconstructed S/R on identical corrected-family OOF folds, truths, masks, inputs and conditions",
            "deployed_S_direct": "Separate product regression and representative diagnosis; deployed scores may have seen training charts and are not OOF predictions",
            "selection_exposure": "Representatives and repeatedly consulted development splits are selection-exposed, not independent evaluation",
            "previous_notes_confirm": {"charts": 106, "families": 99, "already_evaluated": True,
                                       "eligible_as_new_untouched_holdout": False},
            "condition_grouping": "All chart variants, phrases, six layouts, rates and devices from one family stay together; transforms are repeated conditions",
            "finite_mask_gate": "Fix denominators from truth/identity before predictions; a failed or nonfinite candidate prediction fails rather than disappearing from evaluate()",
            "direction_and_band_masks": "Freeze baseline-sign direction groups and truth-based band/gap masks before viewing candidate results",
            "no_harm_gate": "Fix global, required bands, roles, p90/worst and strict-count requirements before candidates. Default substantive worsening allowance is zero.",
            "legacy_gate_warning": "The old v54 precision protocol allowed p90 +0.02. Do not silently inherit that allowance into v55.",
        },
        "fit_accounting": {
            "audit_new_fits": 0, "audit_candidate_results_read": 0,
            "historical_v54": {key: execution[key] for key in
                               ("total_actual_lamp_fits", "actual_lamp_fits_by_role", "completed_configuration_split_executions",
                                "outside_accuracy_evaluations", "BEST_accuracy_evaluations", "counting")},
            "historical_notes_roles_fits": 696,
            "v55_required_units": ["candidate specification", "training-family subset", "fold/split", "output or joint solve",
                                   "actual completed optimizer call", "failed attempt", "cached reuse", "postfreeze evaluation"],
            "not_new_fits": ["replaying coefficients", "prediction mixtures", "inner IRLS iterations", "bootstrap resamples", "layout repeats", "cached shared-R result"],
        },
        "authorization": {"research_only": True, "new_windows_build_authorized": False,
                          "product_source_modified_by_auditor": False,
                          "workflow_dispatch_requested": False, "tag_created": False},
        "workflow_check": {key: workflows[key] for key in
                           ("branch", "workflows_checked", "matching_push_workflows", "uncertain_push_workflows", "branch_filter_check_only")},
        "read_scope": {"private_targets_opened": False, "sealed_outside_opened": False,
                       "private_models_or_predictions_opened": False,
                       "public_source_sha256": {name: sha((REPO / name).read_bytes()) for name in PUBLIC_SOURCES}},
    }
    (HERE / "baseline-manifest.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


if __name__ == "__main__":
    record = freeze()
    print(json.dumps({"source": record["release"]["source_commit"], "cache": record["runtime"]["cache_table"],
                      "timed_rows": record["catalog"]["rows"], "development": 2023, "families": 1394,
                      "outside_targets_opened": False, "workflows": record["workflow_check"]["workflows_checked"],
                      "matching_push_workflows": record["workflow_check"]["matching_push_workflows"]}, indent=2))
