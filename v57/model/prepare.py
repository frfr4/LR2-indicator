"""Freeze reused human role evidence and the full historical regression panel.

This command performs no fitting and reads no outside808 targets. Individual
annotations, routing, family memberships and model inputs remain outside Git.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
AXES = ("NOTES", "TECH", "DELAY", "JACK", "CHORD", "STAMINA", "SCRATCH", "SOF-LAN")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save_once(path, value):
    raw = (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() != raw:
        raise ValueError("Refusing to replace frozen evidence: " + str(path))
    path.write_bytes(raw)


def table(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def counts(rows):
    families = {r["family"] for r in rows}
    return {"charts": len(rows), "families": len(families),
            "single_primary": sum(len(r.get("primary", [])) == 1 for r in rows),
            "multiple_primary": sum(len(r.get("primary", [])) > 1 for r in rows),
            "primary_memberships": dict(Counter(a for r in rows for a in r.get("primary", []))),
            "fold_chart_counts": dict(sorted(Counter(r["fold"] for r in rows).items())),
            "fold_family_counts": dict(sorted(Counter(r["fold"] for r in {r["family"]: r for r in rows}.values()).items()))}


def main(args):
    private = args.private.resolve()
    if private.is_relative_to(REPO):
        raise ValueError("Private inputs must remain outside Git")
    sources = {"current_roles": args.previous / "role-regression.json",
               "historical_primary": REPO / "v53/review/round1.tsv",
               "historical_specialists": REPO / "v53/returns/results/specialists.tsv",
               "family_crosswalk": args.gauge / "family-audit/confirmed-families.json",
               "original_clocks": args.gauge / "prepared/clocks",
               "v54_catalogue": REPO / "v54/results/charts-v54.tsv.gz",
               "legacy_catalogue": REPO / "v53/fingering/results/charts-v53s.tsv.gz"}
    roles = json.loads(sources["current_roles"].read_text())["rows"]
    old = [r for r in table(sources["historical_primary"]) if r["primary"]]
    specialists = table(sources["historical_specialists"])
    cross = {r["md5"]: r for r in json.loads(sources["family_crosswalk"].read_text())["crosswalk"]}
    clocks = {line.split(None, 1)[0] for line in sources["original_clocks"].open()}
    raw_catalogue = gzip.decompress(sources["v54_catalogue"].read_bytes())
    catalogue = {x[0]: list(map(float, x[1:9])) for line in raw_catalogue.decode().splitlines() if (x := line.split("\t"))}
    old_ids = {r["md5"] for r in old}
    specialist_ids = {r["md5"] for r in specialists}
    role_ids = {r["md5"] for r in roles}
    if (len(role_ids), len(old_ids), len(specialist_ids), len(old_ids | specialist_ids)) != (91, 97, 47, 144):
        raise ValueError("Duplicate historical chart identifiers")
    if (len(roles), len(old), len(specialists), len(clocks), len(catalogue)) != (91, 97, 47, 2835, 2640):
        raise ValueError("Historical denominators changed")
    if old_ids & specialist_ids or not role_ids <= old_ids or not old_ids | specialist_ids <= clocks:
        raise ValueError("Panel overlap or clock availability changed")
    latest = {r["md5"]: set(r["primary"]) for r in roles}
    primary_rows = []
    for r in old:
        md = r["md5"]
        primary = r["primary"].replace("+", ",").split(",")
        if md in latest and set(primary) != latest[md]:
            raise ValueError("Primary evidence revision needs explicit reconciliation")
        family = cross[md]["family"]
        fold = int(hashlib.sha256(("v55/notes/family/" + family).encode()).hexdigest()[:8], 16) % 5
        primary_rows.append({"md5": md, "primary": primary, "family": family, "fold": fold,
                             "training_member": md in role_ids, "v54_catalogue_member": md in catalogue,
                             "evidence": "historical chart-level human relative primary, conditions unknown"})
    specialist_rows = []
    for r in specialists:
        md = r["md5"]; family = cross[md]["family"]
        specialist_rows.append({"md5": md, "family": family,
                               "fold": int(hashlib.sha256(("v55/notes/family/" + family).encode()).hexdigest()[:8], 16) % 5,
                               "v54_catalogue_member": md in catalogue,
                               "evidence": "historical JACK registration positive, weak label; not sole primary"})
    for r in roles:
        p = next(x for x in primary_rows if x["md5"] == r["md5"])
        if r["family"] != p["family"] or r["fold"] != p["fold"]:
            raise ValueError("Existing family split changed")
    inputs = {"source_sha256": {k: sha(p) for k, p in sources.items()}, "roles91": roles,
              "historical97": primary_rows, "specialists47": specialist_rows,
              "catalogue2640": catalogue, "all_clock_ids": sorted(clocks),
              "training_population_changed": False, "outside808_targets_opened": False}
    save_once(private / "inputs.json", inputs)
    train_families = {r["family"] for r in roles}
    extra = [r for r in primary_rows if r["md5"] not in role_ids]
    fold_report = []
    for fold in range(5):
        training = [r for r in roles if r["fold"] != fold]
        held = [r for r in roles if r["fold"] == fold]
        fold_report.append({"fold": fold, "training": counts(training), "held": counts(held),
                            "explicit_TECH_training_charts": sum("TECH" in r["primary"] for r in training)})
    report = {"schema": "v57-reused-evidence-1", "source_sha256": inputs["source_sha256"],
              "private_input_sha256": sha(private / "inputs.json"), "training91": counts(roles),
              "historical97": counts(primary_rows), "specialists47": counts(specialist_rows),
              "current91_is_subset_of_old97": True, "common91_primary_changes": 0,
              "historical144_clock_coverage": 144, "historical144_unique_families": len({r["family"] for r in primary_rows + specialist_rows}),
              "historical97_current_catalogue_coverage": sum(r["v54_catalogue_member"] for r in primary_rows),
              "specialists47_current_catalogue_coverage": sum(r["v54_catalogue_member"] for r in specialist_rows),
              "extra6_training_family_overlap": sum(r["family"] in train_families for r in extra),
              "specialists47_training_family_overlap": sum(r["family"] in train_families for r in specialist_rows),
              "folds": fold_report, "fold_rule": "SHA256(v55/notes/family/ + confirmed_family) first8hex modulo5, unchanged",
              "unknown_annotation_conditions": {k: len(roles) for k in ("device", "layout", "rate", "judge")},
              "absolute_numeric_radar_targets": 0, "new_human_labels": 0, "candidate_fits": 0,
              "specialist_registration_used_as_training_label": False,
              "expanded_panel_is_independent_holdout": False,
              "old_private_original_BMS_panel_available": False,
              "reconstruction_scope": "Original microsecond clocks and archived motion; fresh native target axes. Full decoded-BMS controls reported separately.",
              "axes": list(AXES), "unchanged_training_population": True, "outside808_targets_opened": False}
    save_once(HERE / "evidence.json", report)
    print(json.dumps({"training": report["training91"], "historical": report["historical97"],
                      "specialist_charts": 47, "clock_coverage": 144, "actual_fits": 0}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("private", type=Path); p.add_argument("previous", type=Path); p.add_argument("gauge", type=Path)
    main(p.parse_args())
