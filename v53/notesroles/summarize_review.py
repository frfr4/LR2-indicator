"""Join a locked anonymous passage review to source groups, publishing counts only.

This is a scope audit. Whole-chart registrations and one-passage analyst roles
are different units; no accuracy or new model selection is computed here.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import json
from pathlib import Path
from train import digest, json_write

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads(Path(path).read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("public", type=Path)
    a = parser.parse_args()
    if a.private.resolve().is_relative_to(ROOT):
        raise ValueError("Per-case judgments and source key must remain private")
    directory = a.private / "blind-review"
    lock = read(directory / "LOCK.json")
    review_path = directory / lock["review_file"]
    if digest(review_path) != lock["review_sha256"]:
        raise ValueError("The independent blind review changed after locking")
    review = read(review_path)
    key_path = a.private / "blind-panel/key.json"
    key = read(key_path)
    selection = read(a.public / "blind-panel-selection.json")
    if digest(key_path) != selection["private_key_sha256"]:
        raise ValueError("Source key changed after anonymous panel selection")
    frozen = read(a.private / "fits/frozen.json")
    if review["frozen_model_id"] != frozen["frozen_id"]:
        raise ValueError("Review does not refer to the frozen model bundle")
    if datetime.fromisoformat(review["locked_utc"]) < datetime.fromisoformat(frozen["created_utc"]):
        raise ValueError("Review must be locked after development model freeze")
    index_path = a.private / "blind-panel/reviewer/index.json"
    if digest(index_path) != lock["panel_index_sha256"] or key["reviewer_index_sha256"] != lock["panel_index_sha256"]:
        raise ValueError("Anonymous panel identity changed")
    if key["manifest_sha256"] != frozen["sources"]["manifest"] or key["split_sha256"] != frozen["sources"]["split"]:
        raise ValueError("Source key belongs to a different frozen corpus")
    if review["rubric_sha256"] != lock["rubric_sha256"]:
        raise ValueError("Independent review rubric identity changed")
    source = {r["case_id"]: r for r in key["cases"]}
    if len(source) != len(key["cases"]) or {r["case_id"] for r in review["cases"]} != set(source):
        raise ValueError("The review and private source key do not cover the same cases")
    if review["read_scope"]["mapping_or_source_or_model_or_S_read"]:
        raise ValueError("Per-case review was not blind to the source/prediction key")
    primary, presence = defaultdict(Counter), defaultdict(Counter)
    joined = []
    for item in review["cases"]:
        identity = source[item["case_id"]]
        reviewer_input = index_path.parent / (item["case_id"] + ".json")
        if digest(reviewer_input) != item["reviewer_input_sha256"]:
            raise ValueError("Reviewed passage bytes changed")
        labels = identity["labels"]
        if len(labels) != 1 or labels[0] not in ("NOTES", "DELAY"):
            raise ValueError("This fixed panel requires a single source-registration side")
        group = labels[0] + "_source"
        primary[group][item["primary_role"]] += 1
        presence[group]["cases"] += 1
        presence[group]["notes_motion"] += bool(item["notes_motion_present"])
        presence[group]["delay_motion"] += bool(item["delay_motion_present"])
        presence[group]["both"] += bool(item["notes_motion_present"] and item["delay_motion_present"])
        joined.append(dict(case_id=item["case_id"], md5=identity["md5"], title=identity["title"],
                           source_group=group, tables=identity["tables"], review=item))
    aggregate = dict(Counter(item["primary_role"] for item in review["cases"]))
    if aggregate != review["aggregate"]["primary_roles"]:
        raise ValueError("Per-case review does not reproduce its locked aggregate")
    json_write(directory / "joined-after-lock.json", dict(frozen_id=frozen["frozen_id"],
                                                         review_sha256=digest(review_path),
                                                         key_sha256=digest(key_path), cases=joined))
    report = dict(schema="notesroles-locked-review-source-scope-v1", frozen_id=frozen["frozen_id"],
                  cases=len(joined), independent_original_song_families=len({r["family"] for r in key["cases"]}),
                  reviewer_kind="analyst", source_scope="whole chart", reviewed_scope="one original 32-onset passage plus fixed context",
                  source_to_passage_primary={k: dict(v) for k, v in primary.items()},
                  source_to_passage_presence={k: dict(v) for k, v in presence.items()},
                  primary_roles=aggregate, source_key_sha256=digest(key_path),
                  review_sha256=digest(review_path), panel_index_sha256=digest(index_path),
                  selection_report_sha256=digest(a.public / "blind-panel-selection.json"),
                  review_locked_before_source_join=True, selection_uses_model_outputs=False,
                  model_changed=False, actual_fits=0, new_model_predictions=0,
                  accuracy_calculated=False, interpretation="Scope mismatch audit, not errors in the source table or human ground-truth accuracy. A DELAY-registered chart may contain a NOTES-like dense passage; this does not establish its whole-song dominant axis.",
                  limitation="A single analyst and one passage per chart, selected near the 75th percentile of local key NPS; density-biased passage sampling and no actual play records.",
                  code_sha256=digest(__file__))
    json_write(a.public / "blind-source-scope.json", report)
    print(json.dumps({k: report[k] for k in ("cases", "source_to_passage_primary", "source_to_passage_presence", "actual_fits")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
