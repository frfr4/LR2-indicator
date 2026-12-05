"""Check expanded public panel counts/provenance without opening row labels."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
INPUTS = {}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(name):
    path = REPO / name
    INPUTS[name] = sha(path)
    return json.loads(path.read_text())


def main():
    evidence = read("v57/model/evidence.json")
    original = read("v55/notes/evidence.json")
    old_lock = read("v55/notes/training-lock.json")
    old_run = read("v56/notes/R1-lock.json")
    train, extended, specialist = (evidence[key] for key in ("training91", "historical97", "specialists47"))
    assert (train["charts"], train["families"]) == (91,87)
    assert (extended["charts"], extended["families"]) == (97,93)
    assert (specialist["charts"], specialist["families"]) == (47,44)
    assert train["primary_memberships"] == original["primary_memberships"]
    assert train["multiple_primary"] == 12 and extended["multiple_primary"] == 13
    assert specialist["primary_memberships"] == {} and specialist["single_primary"] == 0
    assert evidence["current91_is_subset_of_old97"] and evidence["common91_primary_changes"] == 0
    assert evidence["historical144_clock_coverage"] == train["charts"]+6+specialist["charts"] == 144
    assert evidence["historical144_unique_families"] == extended["families"]+specialist["families"] == 137
    assert evidence["extra6_training_family_overlap"] == evidence["specialists47_training_family_overlap"] == 0
    assert evidence["historical97_current_catalogue_coverage"] == 91
    assert evidence["specialists47_current_catalogue_coverage"] == 43
    assert not evidence["specialist_registration_used_as_training_label"]
    assert evidence["unchanged_training_population"] and not evidence["expanded_panel_is_independent_holdout"]
    assert evidence["absolute_numeric_radar_targets"] == evidence["new_human_labels"] == evidence["candidate_fits"] == 0
    assert not evidence["outside808_targets_opened"]
    sources = evidence["source_sha256"]
    assert sources["current_roles"] == old_lock["human_regression_private_sha256"]
    assert sources["current_roles"] == old_run["input_sha256"]["role-regression.json"]
    assert sources["family_crosswalk"] == original["family_crosswalk_sha256"]
    assert sources["original_clocks"] == original["clock_sha256"]
    public_files = {
        "historical_primary": "v53/review/round1.tsv",
        "historical_specialists": "v53/returns/results/specialists.tsv",
        "legacy_catalogue": "v53/fingering/results/charts-v53s.tsv.gz",
        "v54_catalogue": "v54/results/charts-v54.tsv.gz",
    }
    for key, name in public_files.items():
        # Only the bytes are hashed; individual label rows are never parsed.
        assert sources[key] == sha(REPO / name), name
    assert train["fold_family_counts"] == original["fold_family_counts"]
    assert all(value == 91 for value in evidence["unknown_annotation_conditions"].values())
    folds = evidence["folds"]
    assert len(folds) == 5 and {value["fold"] for value in folds} == set(range(5))
    assert sum(value["held"]["charts"] for value in folds) == 91
    assert sum(value["held"]["families"] for value in folds) == 87
    for value in folds:
        held, fit = value["held"], value["training"]
        assert held["charts"]+fit["charts"] == 91
        assert held["families"]+fit["families"] == 87
        assert held["families"] == train["fold_family_counts"][str(value["fold"])]
        for axis, total in train["primary_memberships"].items():
            assert held["primary_memberships"].get(axis,0)+fit["primary_memberships"].get(axis,0) == total
        assert value["explicit_TECH_training_charts"] == fit["primary_memberships"].get("TECH",0)
    assert [value["fold"] for value in folds if value["explicit_TECH_training_charts"] == 0] == [0]
    source = REPO / "v57/model/prepare.py"
    report = {
        "schema": "v57-expanded-evidence-independent-review-1",
        "reviewed_utc": datetime.now(timezone.utc).isoformat(),
        "fixed_training": {"charts":91,"families":87,"folds":5,"source_labels_unchanged":True},
        "historical_primary_regression": {"charts":97,"families":93,"newly_reconstructed_clock_rows":6,
            "primary_memberships":extended["primary_memberships"],"compound_primary":13,
            "extra6_overlap_with_training_families":0,"independent_accuracy_holdout":False},
        "specialist_regression": {"charts":47,"families":44,"current_catalogue_rows":43,
            "overlap_with_training_families":0,"sole_primary_targets":0,
            "training_label_use":False,"interpretation":"Historical JACK registration positive-recall regression, not exclusive primary truth or new independent accuracy."},
        "all_panel_clocks":144,"all_panel_unique_families":137,
        "TECH_train_zero_fold":0,
        "provenance": {"private_new_inputs_sha256":evidence["private_input_sha256"],
            "old_private_input_hashes_match_frozen_public_manifests":True,
            "public_source_files_hashed_without_parsing_label_rows":list(public_files.values()),
            "prepare_source_sha256":sha(source)},
        "remaining_before_candidate_fit": [
            "Freeze fresh native v54 basis and all97/47 regression baselines, including newly available10 rows outside the product catalogue.",
            "Lock per-axis primary/secondary and compound preservation metrics; registration47 remains weak positive evidence.",
            "Validate source-motion scopes before interpreting selected historical role errors as modeled physical errors.",
        ],
        "scope_limits": {"full_old_BMS_panel_available":evidence["old_private_original_BMS_panel_available"],
            "native_microsecond_clocks_vs_full_BMS_controls_separate":True,
            "raw_family_membership_recomputed_by_auditor":False,
            "researcher_source_family_set_intersections_reviewed":True},
        "input_sha256":INPUTS,"audit_source_sha256":sha(Path(__file__)),
        "new_fits":0,"private_labels_opened":False,"outside808_opened":False,"checks_passed":True,
    }
    target=HERE/"expanded-evidence-review.json"
    if target.exists():raise ValueError("Preserve existing panel review")
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    print(json.dumps({"91_training_preserved":True,"regression_panels":[97,47],
        "extra6_family_overlap":0,"specialist47_family_overlap":0,"TECH_zero_training_fold":0,
        "checks_passed":True},ensure_ascii=False))


if __name__ == "__main__":
    main()
