"""Audit public historical evidence coverage without reading individual labels."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
INPUTS = {}


def read(name):
    path = REPO / name
    raw = path.read_bytes()
    INPUTS[name] = hashlib.sha256(raw).hexdigest()
    return json.loads(raw)


def main():
    roles = read("v55/notes/evidence.json")
    weak = read("v53/tabletransfer/radarlearn/data/summary.json")
    phrases = read("v53/tabletransfer/radarlearn/jackruns/sources/train-summary.json")
    extra = read("v53/tabletransfer/radarlearn/jackruns/sources/additional-summary.json")
    old_reviews = read("v53/tabletransfer/radarlearn/jackruns/sources/role-summary.json")
    assert roles["role_regression_charts"] == 91 and roles["role_regression_families"] == 87
    assert roles["single_primary"] + roles["multiple_primary"] == 91
    assert roles["primary_memberships"]["JACK"] == 18
    assert roles["primary_memberships"]["CHORD"] == 17
    assert roles["primary_memberships"]["TECH"] == 1
    assert sum(roles["primary_memberships"].values()) == 104
    assert roles["source_annotation_rows"] == 101
    assert roles["omitted"] == {"not_in_v54_timed_catalog": 6, "no_explicit_primary": 4}
    assert all(role["explicit_primary"] == role["declared_tech"] == 0 for role in weak["roles"].values())
    assert phrases["charts"] == 2067 and phrases["families"] == 1255
    assert phrases["with_signal"] + phrases["unmarked"] == phrases["charts"]
    assert phrases["exact_hits_charts"] == {"2": 4}
    assert all(row["declared_charts"]["alternating_short_explicit"] == 0 for row in old_reviews["cohorts"].values())
    assert extra["candidate_charts"] == extra["confirmed_sp7"] == 48
    assert extra["disjoint_charts"] == extra["disjoint_families"] == 13
    assert sum(sum(value.values()) for value in extra["charts_by_hits_and_reproduction"].values()) == 14
    result = {
        "schema": "v57-public-evidence-provenance-review-1",
        "reviewed_utc": datetime.now(timezone.utc).isoformat(),
        "historical_human_roles": {
            key: roles[key] for key in ("source_user_annotation_sha256", "source_annotation_rows",
                "role_regression_charts", "role_regression_families", "single_primary", "multiple_primary",
                "primary_memberships", "omitted", "annotation_condition_unknown_counts", "fold_rule", "fold_family_counts")
        },
        "historical_human_interpretation": {
            "valid_evidence": "Chart-level primary/secondary relations as recorded; no new absolute score labels.",
            "TECH_primary_count": 1,
            "TECH_OOF_limitation": "Holding out its sole primary-family necessarily leaves a fold with zero explicit TECH-primary training charts; disclose this rather than claim broad TECH generalization.",
            "compound_primary_charts": 12,
            "compound_gate": "Every declared primary axis must be assessed, including the fixed0.8 share-of-maximum criterion and preservation of existing passing cases. One correct argmax does not validate all compound roles.",
            "conditions": "All91 device/layout/rate/judge unknown; six-layout/two-device mechanical repeats are not twelve human truth rows.",
            "selection_exposure": "Historical repeatedly used development evidence, not fresh independent human accuracy.",
        },
        "weak_evidence_inventory": {
            "roles": {name: {key: row[key] for key in ("charts", "families", "labeled", "unlabeled", "labels", "explicit_primary", "declared_tech")}
                      for name, row in weak["roles"].items()},
            "external_confirm_labels": weak["external_confirm_labels"],
            "external_confirm_evidence": weak["external_confirm_evidence"],
            "external_confirm_HARD_targets": weak["external_confirm_hard"],
            "limitations": [
                "Specialist registration indicates positive presence, not exclusive or dominant axis.",
                "JACK_OR_CHORD does not distinguish a sustained lane from a repeated grip.",
                "SIMULTANEOUS does not certify common-key repetition; GRIP_COMPLEX does not certify TECH-primary.",
                "Unmentioned or unregistered is unobserved, not a negative label.",
                "Source panels use distinct historical family graphs; do not merge them without a new frozen crosswalk.",
            ],
        },
        "historical_phrase_text": {
            "strict_training_charts": phrases["charts"], "strict_training_families": phrases["families"],
            "distinct_charts_by_kind": phrases["distinct_charts_by_kind"],
            "distinct_families_by_kind": phrases["distinct_families_by_kind"],
            "exact_hits_charts": phrases["exact_hits_charts"],
            "explicit_alternating_short_in_reported_panels": 0,
            "meaning": "A short-rehit mention certifies neither lane handoff nor whole-chart TECH dominance; unsized vertical/anchor/chord words do not certify4+ or repeated common-core.",
        },
        "historical_additional_structure": {
            "retrieved_SP7": 48, "connected_or_uncertain": extra["connected_or_uncertain"],
            "disjoint_charts_at_old_review": 13, "disjoint_families_at_old_review": 13,
            "counted_motion_combinations": 14,
            "charts_by_hits_and_reproduction": extra["charts_by_hits_and_reproduction"],
            "meaning": "Past post-selection structural examples; verify raw-time counted motion, not new v57 independent difficulty or primary-axis truth.",
        },
        "next_manifest_requirements": {
            "old97_and_specialist47": "If available, freeze input checksum, inclusion/omission, family overlap, raw v54 baseline and provenance before candidate fits. Preserve91/87 training unless an explicit versioned protocol says otherwise.",
            "specialist47": "Registration-recall regression only; do not manufacture sole-primary or negative-other-axis truth.",
            "private_input_integrity": "Researcher verifies actual private bytes; auditor compares public checksums and accounting without opening row labels.",
        },
        "forbidden_target_promotions": [
            "previous three motion seeds -> exact score or error-direction truth",
            "TOTAL/lamp reference -> neutral JACK/CHORD/TECH target",
            "LN-dominant unknown mechanism -> modeled jack-family target",
            "4-key Chordjack/JackSpeed or7-key MinaCalc ->7-key absolute truth",
            "code-detected motion -> human dominant-role judgment",
        ],
        "learning_may_continue": "Existing relative human evidence and disclosed common mechanical hypotheses can support experiments without newly invented numeric labels or repeated user approval.",
        "input_sha256": INPUTS, "new_fits": 0, "private_labels_opened": False,
        "outside808_opened": False, "checks_passed": True,
        "audit_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    path = HERE / "evidence-review.json"
    if path.exists():
        raise ValueError("Preserve existing evidence review; use a new version for changed evidence")
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True)+"\n")
    print(json.dumps({"human_roles": [91,87], "primary_memberships": roles["primary_memberships"],
        "compound_primary": 12, "TECH_scope_limited": True,
        "weak_evidence_promoted_to_primary": False, "private_labels_opened": False,
        "new_fits": 0, "checks_passed": True}, ensure_ascii=False))


if __name__ == "__main__":
    main()
