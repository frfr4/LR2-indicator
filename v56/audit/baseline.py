"""Freeze the v54 product and reviewed public evidence before v56 fits.

The auditor reads public repository files and adopted native source only.
Private targets, player rows, original BMS, fitted models/predictions and the
historical outside-808 targets are not opened. Input fingerprints are audited
against prior public manifests; researchers must verify actual private bytes.
"""
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import json
from pathlib import Path
import subprocess

from workflows import audit as workflow_audit, BRANCH

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
RUNTIME = REPO.parent / "OpenLR2-v54-final"
RELEASE_SOURCE = "887dbc5cdfb09ecb27e23adefd4224066f28022e"
PUBLIC = [
    "AGENTS.md", "v54/후속작업방식.md", "v54/builds/results/windows-release.json",
    "v54/results/catalog-manifest.json", "v54/results/catalog-verification.json",
    "v54/gauge/corrected-inputs.json", "v54/gauge/corrected-auxiliary.json",
    "v54/gauge/corrected-protocol.json", "v54/gauge/family-confirmation.json",
    "v55/audit/baseline-manifest.json", "v55/audit/results-audit.json",
    "v55/gauge/protocol.json", "v55/gauge/evaluation.py",
    "v55/notes/evidence.json", "v55/notes/protocol.json",
    "v55/notes/contracts.py", "v55/notes/training-lock.json",
    "v55/notes/recovery-evaluation.json", "v55/CURRENT.md",
    "v55/corrections/20261206/selection/scope.json",
    "v55/corrections/20261206/selection/select.py",
    "v55/corrections/20261206/selection/inspection.json",
    "v55/corrections/20261206/hard-poor/results.json",
    "v55/corrections/20261206/completion.json",
]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=REPO)


def read(name):
    if name not in PUBLIC:
        raise ValueError("Outside public baseline allowlist: " + name)
    return json.loads((REPO / name).read_bytes())


def write_frozen(path, value):
    raw = (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if path.exists() and path.read_bytes() != raw:
        raise ValueError("Preserve existing audit freeze: " + str(path))
    path.write_bytes(raw)


def freeze():
    branch = git("branch", "--show-current").decode().strip()
    assert branch == BRANCH, branch
    previous = read("v55/audit/baseline-manifest.json")
    release = read("v54/builds/results/windows-release.json")
    catalog = read("v54/results/catalog-manifest.json")
    cohort = read("v54/gauge/corrected-inputs.json")
    auxiliary = read("v54/gauge/corrected-auxiliary.json")
    notes = read("v55/notes/evidence.json")
    review = read("v55/corrections/20261206/selection/scope.json")
    assert release["source_commit"] == RELEASE_SOURCE
    assert catalog["cache_table"] == release["cache_table"] == "radar_v54_da2f46ca2ac806fe_chart"
    packed = (REPO / "v54/results/charts-v54.tsv.gz").read_bytes()
    table = gzip.decompress(packed)
    assert sha(packed) == catalog["gzip_sha256"] and sha(table) == catalog["tsv_sha256"]
    rows = [line.split(b"\t") for line in table.splitlines()]
    assert len(rows) == len({row[0] for row in rows}) == catalog["rows"] == 2640
    assert all(len(row) == 15 and row[-1] == b"timed" for row in rows)

    product = previous["product_source_sha256"]
    for name, expected in product.items():
        raw = (REPO / name).read_bytes()
        assert sha(raw) == expected
        assert raw == git("show", RELEASE_SOURCE + ":" + name), name
    runtime_record = RUNTIME / "LR2/chart_radar/v54-install.json"
    install = json.loads(runtime_record.read_bytes())
    assert install["cache_table"] == catalog["cache_table"]
    assert install["catalog_file"] == "charts-v54.tsv" and install["gauge_model"] == "unchanged S"
    native = read("v55/corrections/20261206/hard-poor/results.json")["native_header_sha256"]
    for name, expected in {**native, **install["installed_sha256"]}.items():
        assert sha((RUNTIME / name).read_bytes()) == expected, name
    assert sha(runtime_record.read_bytes()) == read("v55/corrections/20261206/hard-poor/results.json")["source_sha256"]["v54-install.json"]
    assert cohort["development_charts"] == 2023 and cohort["development_families"] == 1394
    assert cohort["reference_targets"] == [987, 977]
    assert cohort["historical_outside_charts"] == 808 and cohort["quarantined_development_charts"] == 4
    assert cohort["outside_targets_opened"] is False and cohort["outside_denominator_expanded"] is False
    assert auxiliary["cohort_sha256"] == cohort["development_sha256"]
    assert auxiliary["auxiliary_fold_sets"] == 10
    assert notes["role_regression_charts"] == 91 and notes["role_regression_families"] == 87
    assert sum(notes["fold_family_counts"].values()) == 87
    assert notes["baseline_timed_charts"] == 2640
    assert notes["baseline_catalog_sha256"] == catalog["tsv_sha256"]
    seeds = [r for r in review["entries"] if r["disposition"] == "motion_inspection_seed"]
    assert len(seeds) == 3 and all(r["numeric_target_validated"] is False for r in seeds)
    assert review["evaluation_policy"]["remove_any_existing_row"] is False
    historical = {}
    for raw_name in git("ls-tree", "-r", "-z", "--name-only", "HEAD", "--", "v55").split(b"\0"):
        if raw_name:
            name = raw_name.decode()
            raw = (REPO / name).read_bytes()
            assert raw == git("show", "HEAD:" + name), name
            historical[name] = sha(raw)
    workflows = workflow_audit()
    assert workflows["workflows_checked"] == 45
    assert not workflows["matching_push_workflows"] and not workflows["uncertain_push_workflows"]
    write_frozen(HERE / "workflow-check.json", workflows)
    now = datetime.now(timezone.utc)
    record = {
        "schema": "v56-independent-baseline-manifest-1",
        "frozen_at_utc": now.isoformat(timespec="seconds"),
        "frozen_at_kst": now.astimezone(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
        "research_branch": branch,
        "research_start_commit": git("rev-parse", "HEAD").decode().strip(),
        "release_source_commit": RELEASE_SOURCE,
        "release_tag": release["release_tag"],
        "release_zip_sha256_from_committed_record": release["zip_sha256"],
        "runtime": {k: install[k] for k in ("version", "cache_table", "catalog_file", "catalog_policy", "gauge_model")},
        "runtime_install_sha256": sha(runtime_record.read_bytes()),
        "runtime_installed_sha256": install["installed_sha256"],
        "native_header_sha256": native,
        "product_source_sha256": product,
        "product_files_equal_release": True,
        "historical_v55_sha256": historical,
        "catalog": {"rows": 2640, "timed": 2640, "gzip_sha256": sha(packed), "tsv_sha256": sha(table),
                    "labels": "Computed predictions, not human targets"},
        "gauge_cohort": {k: cohort[k] for k in ("development_charts", "development_families", "reference_targets", "development_sha256", "prepared_sha256", "confirmed_crosswalk_sha256", "fold_rule")},
        "gauge_auxiliary": {"fold_sets": 10, "training_fold_only": True, "source_sha256": sha((REPO / "v54/gauge/corrected-auxiliary.json").read_bytes())},
        "notes_cohort": {k: notes[k] for k in ("role_regression_charts", "role_regression_families", "source_user_annotation_sha256", "family_crosswalk_sha256", "fold_rule", "fold_family_counts", "clock_sha256", "baseline_historical_regression_winner_agreement", "annotation_condition_unknown_counts")},
        "reviewed_motion_seeds": [{k: r[k] for k in ("md5", "title", "family", "original")} for r in seeds],
        "seed_role": "Motion hypotheses and source inspection, not numeric targets or independent accuracy validation",
        "scope": {"LN_dominant_motion_unsupported": True, "any_LN_is_not_automatic_exclusion": True,
                  "TOTAL_lamp_cost_not_motion_target": True, "whole_cohort_rows_removed": 0,
                  "outside808_targets_opened": False, "new_human_judgments": 0},
        "required_gate": {
            "gauge": "Both fixed splits separately; all and every nonempty band MAE/p90/max, baseline-direction errors and strict-hit counts cannot worsen; preserve 2023/1394 and every fixed truth mask.",
            "notes": "Preserve 91/87, all role/band/unknown-band18 denominators and baseline-matched cases; assess direct historical regression separately from family OOF. Recalculate all2640 rows; no missing/nonfinite row may disappear.",
            "physical": "Preserve original timing and six layouts/two devices. Raw/display JACK speed nondecrease, actual prefix fatigue and recovery, same-motor controls, scratch/geometry attribution and no per-song exceptions/caps/output sorting.",
            "adoption": "Aggregate development success alone is insufficient: require candidate native integration, original-chart controls and catalogue/cache consistency against frozen v54 before product adoption.",
            "tolerance": "Substantive worsening allowance0; floating arithmetic epsilon is not a decreased integer-hit allowance.",
        },
        "audit_limits": {"private_bytes_opened": False, "private_models_or_predictions_opened": False,
                         "private_input_hashes": "Pinned public manifests only; researcher must verify private bytes and record checks.",
                         "selection_exposure": "Repeated development and historical91 human-role regression are not untouched validation.",
                         "release_archive_reopened": False},
        "authorization": {"audit_new_fits": 0, "windows_builds": 0, "workflow_dispatch": False, "new_tag": False},
        "workflow_check": {k: workflows[k] for k in ("branch", "workflows_checked", "matching_push_workflows", "uncertain_push_workflows")},
        "public_source_sha256": {name: sha((REPO / name).read_bytes()) for name in PUBLIC},
        "audit_source_sha256": {name: sha((HERE / name).read_bytes()) for name in ("baseline.py", "workflows.py")},
    }
    write_frozen(HERE / "baseline-manifest.json", record)
    return record


if __name__ == "__main__":
    result = freeze()
    print(json.dumps({"product_files": len(result["product_source_sha256"]),
                      "native_headers": len(result["native_header_sha256"]),
                      "historical_v55_files": len(result["historical_v55_sha256"]),
                      "catalogue_rows": 2640, "gauge_charts_families": [2023, 1394],
                      "notes_charts_families": [91, 87], "motion_seeds": 3,
                      "workflow_push_matches": 0, "private_inputs_read": False}, indent=2))
