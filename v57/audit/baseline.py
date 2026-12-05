"""Freeze the deployed v54 product and v53-v56 history before v57 fitting.

The auditor opens public source/reports and adopted native source only. Private
targets, player records, original BMS, fitted coefficients and outside808 are
not inspected. Private training fingerprints are pinned to public manifests;
the researcher must verify actual private input bytes before a round lock.
"""
from collections import Counter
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
PUBLIC = (
    "AGENTS.md", "v54/후속작업방식.md", "v54/builds/results/windows-release.json",
    "v54/results/catalog-manifest.json", "v54/results/catalog-verification.json",
    "v54/gauge/corrected-inputs.json", "v54/gauge/corrected-auxiliary.json",
    "v54/gauge/corrected-protocol.json", "v54/gauge/family-confirmation.json",
    "v55/notes/evidence.json", "v55/notes/training-lock.json",
    "v55/CURRENT.md", "v55/corrections/20261206/selection/scope.json",
    "v56/audit/baseline-manifest.json", "v56/audit/results-audit.json",
    "v56/completion.json", "v56/final-verification.json",
    "v53/tabletransfer/radarlearn/data/summary.json",
    "v53/tabletransfer/radarlearn/jackroles/README.md",
    "v53/tabletransfer/radarlearn/jackruns/README.md",
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=REPO)


def read(name):
    if name not in PUBLIC:
        raise ValueError("Outside public baseline allowlist: " + name)
    return json.loads((REPO / name).read_bytes())


def freeze_file(path, value):
    raw = (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)+"\n").encode()
    if path.exists() and path.read_bytes() != raw:
        raise ValueError("Preserve existing audit freeze: " + str(path))
    path.write_bytes(raw)


def tree_blobs(commit, paths):
    result = {}
    for line in git("ls-tree", "-r", "-z", commit, "--", *paths).split(b"\0"):
        if not line:
            continue
        metadata, name = line.split(b"\t", 1)
        mode, kind, object_id = metadata.split(b" ")
        if kind != b"blob":
            raise ValueError("Unexpected historical tree entry")
        result[name.decode()] = object_id.decode()
    return result


def checked_tree(commit, paths):
    # Hash the actual working bytes with Git's blob prefix, without launching
    # thousands of subprocesses or printing file contents.
    assert git("rev-parse", "--show-object-format").strip() == b"sha1"
    result = {}
    for name, blob in tree_blobs(commit, paths).items():
        raw = (REPO / name).read_bytes()
        actual = hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
        assert actual == blob, name
        result[name] = sha(raw)
    return result


def freeze():
    branch = git("branch", "--show-current").decode().strip()
    assert branch == BRANCH, branch
    start = git("rev-parse", "HEAD").decode().strip()
    old = read("v56/audit/baseline-manifest.json")
    prior_audit = read("v56/audit/results-audit.json")
    complete = read("v56/completion.json")
    assert prior_audit["checks_passed"] and not prior_audit["partial"]
    assert complete["product_adoptions"] == complete["product_integrations"] == 0
    release = read("v54/builds/results/windows-release.json")
    catalog = read("v54/results/catalog-manifest.json")
    cohort = read("v54/gauge/corrected-inputs.json")
    notes = read("v55/notes/evidence.json")
    scope = read("v55/corrections/20261206/selection/scope.json")
    assert release["source_commit"] == RELEASE_SOURCE
    assert catalog["cache_table"] == release["cache_table"] == "radar_v54_da2f46ca2ac806fe_chart"
    packed = (REPO / "v54/results/charts-v54.tsv.gz").read_bytes()
    table = gzip.decompress(packed)
    assert sha(packed) == catalog["gzip_sha256"] and sha(table) == catalog["tsv_sha256"]
    rows = [line.split(b"\t") for line in table.splitlines()]
    assert len(rows) == len({row[0] for row in rows}) == catalog["rows"] == 2640
    assert all(len(row) == 15 and row[-1] == b"timed" for row in rows)
    product = checked_tree(RELEASE_SOURCE, list(old["product_source_sha256"]))
    assert product == old["product_source_sha256"] and len(product) == 71
    install_path = RUNTIME / "LR2/chart_radar/v54-install.json"
    install_raw = install_path.read_bytes()
    install = json.loads(install_raw)
    assert sha(install_raw) == old["runtime_install_sha256"]
    assert install["cache_table"] == catalog["cache_table"]
    assert install["catalog_file"] == "charts-v54.tsv" and install["gauge_model"] == "unchanged S"
    native = old["native_header_sha256"]
    for name, expected in {**native, **install["installed_sha256"]}.items():
        assert sha((RUNTIME / name).read_bytes()) == expected, name
    assert len(native) == 103 and len(install["installed_sha256"]) == 8
    historical = checked_tree(start, ["v53", "v54", "v55", "v56"])
    history_counts = dict(sorted(Counter(name.split("/")[0] for name in historical).items()))
    assert set(history_counts) == {"v53", "v54", "v55", "v56"}
    assert cohort["development_charts"] == 2023 and cohort["development_families"] == 1394
    assert cohort["reference_targets"] == [987, 977]
    assert cohort["historical_outside_charts"] == 808 and not cohort["outside_targets_opened"]
    assert notes["role_regression_charts"] == 91 and notes["role_regression_families"] == 87
    assert notes["primary_memberships"]["JACK"] == 18
    assert notes["primary_memberships"]["CHORD"] == 17
    assert notes["primary_memberships"]["TECH"] == 1
    assert notes["single_primary"] == 79 and notes["multiple_primary"] == 12
    assert sum(notes["fold_family_counts"].values()) == 87
    assert all(value == 91 for value in notes["annotation_condition_unknown_counts"].values())
    assert scope["evaluation_policy"]["remove_any_existing_row"] is False
    workflows = workflow_audit()
    assert workflows["workflows_checked"] == 45
    assert not workflows["matching_push_workflows"] and not workflows["uncertain_push_workflows"]
    freeze_file(HERE / "workflow-check.json", workflows)
    now = datetime.now(timezone.utc)
    result = {
        "schema": "v57-independent-baseline-manifest-1",
        "frozen_utc": now.isoformat(timespec="seconds"),
        "frozen_kst": now.astimezone(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
        "research_branch": branch, "research_start_commit": start,
        "release_source_commit": RELEASE_SOURCE, "release_tag": release["release_tag"],
        "release_zip_sha256_from_committed_record": release["zip_sha256"],
        "runtime": {key: install[key] for key in ("version", "cache_table", "catalog_file", "catalog_policy", "gauge_model")},
        "runtime_install_sha256": sha(install_raw),
        "runtime_installed_sha256": install["installed_sha256"],
        "native_header_sha256": native, "product_source_sha256": product,
        "product_files_equal_release": True,
        "historical_v53_v56_sha256": historical,
        "historical_file_counts": history_counts,
        "catalog": {"rows": 2640, "timed": 2640, "gzip_sha256": sha(packed), "tsv_sha256": sha(table),
                    "meaning": "Computed product predictions, not human target numbers"},
        "gauge_cohort": {key: cohort[key] for key in ("development_charts", "development_families", "reference_targets", "development_sha256", "prepared_sha256", "confirmed_crosswalk_sha256", "fold_rule")},
        "human_roles": {key: notes[key] for key in ("source_user_annotation_sha256", "source_annotation_rows", "role_regression_charts", "role_regression_families", "single_primary", "multiple_primary", "omitted", "primary_memberships", "family_crosswalk_sha256", "fold_rule", "fold_family_counts", "clock_sha256", "baseline_historical_regression_winner_agreement", "annotation_condition_unknown_counts")},
        "scope": {
            "requested_axes": ["JACK", "CHORD", "TECH"],
            "previous_three_seeds_are_not_current_numeric_truth_or_exhaustive_panel": True,
            "LN_dominant_motion_unsupported": True, "any_LN_is_not_automatic_exclusion": True,
            "TOTAL_and_lamp_reference_not_physical_axis_targets": True,
            "preserve_full_fixed_evaluation_and_family_boundaries": True,
            "new_human_evaluations": 0, "outside808_targets_opened": False,
        },
        "required_gate": {
            "roles": "Keep91/87 and all primary/compound roles, empty/unknown strata and prior-matched cases; show axis-specific coverage and family OOF separately. TECH primary1 is not broad TECH accuracy.",
            "motion": "Inspect JACK sustained same-lane4+; CHORD common-core and disjoint alternating chords; TECH2/3-hit handoff and nonrepeat technique. Preserve compounds and actual all-strike timing/history.",
            "controls": "Both devices/six layouts; raw and displayed JACK acceleration; separately declared CHORD/TECH acceleration expectations; no per-song exception, density-only shortcut, output blend/sort, caps or other-axis compensation. Explicit LN-unmodeled and TOTAL causal controls.",
            "whole": "Same2640 full catalogue and frozen2023/1394 lamp development comparison, per-axis/role/band/tail and all predeclared conditions. No post-result missing-row removal.",
            "adoption": "Zero substantive worsening and all mandatory controls; original-v54 comparison plus native candidate integration and catalogue/cache consistency before any product adoption.",
        },
        "audit_limits": {
            "private_target_or_model_bytes_opened": False, "private_original_BMS_opened": False,
            "adopted_private_native_source_bytes_hashed": True,
            "private_training_input_fingerprints": "Pinned public manifests; actual bytes require researcher confirmation before candidate fitting.",
            "historical_selection_exposure": "Old role labels and controls are development regression evidence, not untouched new accuracy data.",
            "new_fits": 0, "Windows_builds": 0,
        },
        "workflow_check": {key: workflows[key] for key in ("branch", "workflows_checked", "matching_push_workflows", "uncertain_push_workflows")},
        "public_source_sha256": {name: sha((REPO / name).read_bytes()) for name in PUBLIC},
        "audit_source_sha256": {name: sha((HERE / name).read_bytes()) for name in ("baseline.py", "workflows.py")},
    }
    freeze_file(HERE / "baseline-manifest.json", result)
    return result


if __name__ == "__main__":
    result = freeze()
    print(json.dumps({"product_files": len(result["product_source_sha256"]),
        "native_headers": len(result["native_header_sha256"]),
        "installed_files": len(result["runtime_installed_sha256"]),
        "historical_file_counts": result["historical_file_counts"],
        "catalogue_rows": result["catalog"]["rows"],
        "role_memberships": result["human_roles"]["primary_memberships"],
        "workflow_push_matches": 0, "private_targets_read": False}, ensure_ascii=False, indent=2))
