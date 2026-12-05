"""Apply reviewed motion scope before any residual-based prioritization.

This entry point reads only public identities, public source diagnostics and the
superseding scope manifest. It never reads targets, predictions or player rows.
The historical v55/gauge/representatives.py is preserved as executed history.
Rejecting numeric_training means this review cannot be exported as validated
numeric labels. It does not prohibit later common-model learning from justified
qualitative, pattern, relative or other independently supported evidence.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
DISPOSITIONS = {
    "motion_inspection_seed",
    "gauge_rule_diagnostic_only",
    "out_of_scope_ln",
    "not_selected_no_supported_error_claim",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_review(path: Path) -> dict:
    review = json.loads(path.read_text(encoding="utf-8"))
    if review["schema"] != "v55-motion-selection-correction-1":
        raise ValueError("Unsupported scope manifest")
    sources = review["immutable_sources"]
    for source in sources.values():
        actual = REPO / source["path"]
        if sha(actual) != source["sha256"]:
            raise ValueError("Immutable source changed: " + source["path"])
    old = json.loads((REPO / sources["historical_selection"]["path"]).read_text())
    motion = json.loads((REPO / sources["source_motion"]["path"]).read_text())
    old_rows = {row["md5"]: row for row in old["selected"]}
    motion_rows = {row["md5"]: row for row in motion["charts"]}
    entries = review["entries"]
    if len(entries) != len(old_rows) or {r["md5"] for r in entries} != set(old_rows):
        raise ValueError("Scope review must account for every historical representative exactly once")
    for row in entries:
        previous = old_rows[row["md5"]]
        source_motion = motion_rows[row["md5"]]
        for key in ("title", "family", "original"):
            if row[key] != previous[key]:
                raise ValueError("Identity/provenance mismatch: " + row["md5"])
        if row["LN_heads"] != source_motion["LN_heads"]:
            raise ValueError("LN source diagnostic mismatch: " + row["md5"])
        if row["disposition"] not in DISPOSITIONS:
            raise ValueError("Unreviewed disposition: " + row["md5"])
        if row["disposition"] == "motion_inspection_seed":
            if not (row["reviewed_priority"] is True
                    and row["mechanical_scope"] == "supported_motion_inspection"
                    and row["causal_class"] == "motion_error_hypothesis_requires_inspection"
                    and row["original"]["status"] == "verified"):
                raise ValueError("Motion seed failed scope/attribution/identity gate: " + row["md5"])
        if row["numeric_motion_target"] is not None or row["numeric_target_validated"] is not False:
            raise ValueError("This correction establishes priorities, not validated numeric targets")
    return review


def select(review: dict, purpose: str) -> dict:
    seeds = [row for row in review["entries"] if row["disposition"] == "motion_inspection_seed"]
    # MD5s only identify reviewed specimens. Runtime scores and model features
    # never inspect this manifest, and this function contains no song exception.
    selected = [{key: row[key] for key in ("md5", "title", "family", "original")}
                for row in seeds]
    return {
        "schema": "v55-motion-scope-gate-result-1",
        "purpose": purpose,
        "status": "inspection_only" if purpose == "inspection" else "blocked_unvalidated_targets",
        "scope_counts": dict(sorted(Counter(row["disposition"] for row in review["entries"]).items())),
        "motion_inspection_seeds": selected,
        "numeric_motion_training_rows": [],
        "numeric_motion_training_ready": False,
        "residuals_read": False,
        "player_rows_read": False,
        "new_fits": 0,
        "evaluation_rows_removed": 0,
        "frozen_development_charts": 2023,
        "policy": "Inspect these three originals before defining motion corrections; lamp residuals and recommendation anchors are not neutral-motion targets.",
        "numeric_training_restriction": "This scope-only manifest cannot supply validated numeric motion labels; this is not a blanket pause on future learning.",
        "future_learning_policy": "Freeze a justified hypothesis, evidence and comparison before later common-model experiments; qualitative, pattern or relative evidence may support them without repeated user approval.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=HERE / "scope.json")
    parser.add_argument("--purpose", choices=("inspection", "numeric_training"), default="inspection")
    args = parser.parse_args()
    review = load_review(args.manifest)
    result = select(review, args.purpose)
    result["manifest_sha256"] = sha(args.manifest)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    if args.purpose == "numeric_training":
        print("This scope-only review cannot be exported as validated numeric motion targets; later evidence-based common-model learning remains permitted.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
