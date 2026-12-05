"""Freeze directional examples from existing human primary/secondary relations.

No new absolute radar targets, per-song fitting weights, or candidate predictions
are made here. Individual role rows and selected IDs stay outside Git.
"""
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parents[1]
WORK = REPO.parent
SOURCE = WORK / "v55-private/notes/role-regression.json"
PRIVATE = WORK / "v57-private/selection"
PUBLIC = Path(__file__).resolve().parent / "selection"
AXES = ("NOTES", "TECH", "DELAY", "JACK", "CHORD", "STAMINA", "SCRATCH", "SOF-LAN")
SIX = (0, 1, 2, 3, 4, 6)
TARGET = ("JACK", "CHORD", "TECH")


def save_new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(path)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def main():
    raw = SOURCE.read_bytes()
    rows = json.loads(raw)["rows"]
    assert len(rows) == 91 and len({r["family"] for r in rows}) == 87
    diagnostics, guards, summaries = [], [], {}
    failed = Counter()
    for r in rows:
        value = r["baseline"]
        winner = max(SIX, key=lambda j: value[j])
        if AXES[winner] not in r["primary"]:
            failed["+".join(r["primary"]) + " -> " + AXES[winner]] += 1
        if AXES[winner] in TARGET and AXES[winner] not in r["primary"]:
            diagnostics.append({**r, "selected_reason": "existing explicit primary below a targeted axis",
                                "physical_scope_pending": True, "numeric_target_created": False})
    for axis in TARGET:
        i = AXES.index(axis)
        labelled = [r for r in rows if axis in r["primary"]]
        eligible = [r for r in labelled if AXES[max(SIX, key=lambda j: r["baseline"][j])] in r["primary"]]
        def margin(r):
            own = max(r["baseline"][AXES.index(a)] for a in r["primary"])
            other = max(r["baseline"][j] for j in SIX if AXES[j] not in r["primary"])
            return (own - other) / max(1., own)
        # One low-margin historical positive per target axis is for inspection;
        # all 91 cases remain in the required evaluation and original folds.
        if eligible:
            chosen = min(eligible, key=lambda r: (margin(r), r["md5"]))
            guards.append({**chosen, "inspection_axis": axis,
                           "selected_reason": "smallest existing correct primary margin for this axis",
                           "special_training_weight": False, "numeric_target_created": False})
        pairs = [(r["baseline"][AXES.index(a)], r["baseline"][i])
                 for r in rows if axis in r["secondary"] for a in r["primary"]]
        summaries[axis] = {
            "primary_memberships": len(labelled),
            "secondary_memberships": sum(axis in r["secondary"] for r in rows),
            "target_nonprimary_above_best_declared_primary": sum(
                axis not in r["primary"] and r["baseline"][i] > max(r["baseline"][AXES.index(a)] for a in r["primary"])
                for r in rows),
            "explicit_primary_to_this_secondary_pairs": len(pairs),
            "violated_explicit_pairs": sum(b >= a for a, b in pairs),
        }
    selected = {"directional_diagnostics": diagnostics, "positive_inspection_guards": guards}
    save_new(PRIVATE / "selected.json", selected)
    summary = {
        "schema": "v57-historical-directional-inspection-1",
        "frozen_kst": datetime.now(ZoneInfo("Asia/Seoul")).isoformat(timespec="seconds"),
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "selector_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "private_selection_sha256": hashlib.sha256((PRIVATE / "selected.json").read_bytes()).hexdigest(),
        "historical_charts": 91, "historical_families": 87,
        "previous_winner_failures": dict(failed), "axis_relations": summaries,
        "directional_diagnostics": len(diagnostics), "positive_inspection_guards": len(guards),
        "selection_uses_candidate_predictions": False, "new_absolute_targets": 0,
        "special_training_weights": 0, "candidate_fits": 0,
        "all_original_rows_and_folds_retained": True,
        "physical_scope_still_requires_original_LN_TOTAL_motion_check": True,
        "meaning": "Historical relative-role errors and fragile true positives for motion inspection; not new independent human accuracy.",
    }
    save_new(PUBLIC / "summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
