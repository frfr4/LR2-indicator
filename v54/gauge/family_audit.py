"""Audit historical gauge folds against later source-only family metadata.

No difficulty values, predictions or player records are loaded. Per-chart
crosswalks and titles remain in a private destination; the public report contains
only counts, hashes and scope limitations. The historical split is not changed.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "v53/notesroles"))
import collect
sys.path.insert(0, str(REPO / "v53/research"))
import cohort


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("metadata", type=Path)
    p.add_argument("private", type=Path)
    p.add_argument("--public", type=Path)
    p.add_argument("--allow-current", action="store_true",
                   help="Use separately saved .current.json only for unavailable pinned sources")
    args = p.parse_args()
    root = args.private.resolve()
    if root.is_relative_to(REPO):
        raise ValueError("Per-chart family audit must remain outside the repository")
    root.mkdir(exist_ok=True, parents=True)
    original = cohort.keyed(cohort.lines("original-titles.tsv"))
    legacy = cohort.archive_rows("personal-titles.tsv")
    ref = {r["md5"]: {"group": r["group"]} for r in csv.DictReader(
        cohort.lines("radar-v53-source/v52/validation.tsv"), delimiter="\t")}
    keys = sorted(original)
    old_family, old_split = cohort.families(keys, original, ref)
    old = {k: {"family": str(f), "split": str(s),
               "fold": int(hashlib.sha256(str(f).encode()).hexdigest()[:8], 16) % 5,
               "fold_T1": int(hashlib.sha256(("T1/"+str(f)).encode()).hexdigest()[:8], 16) % 5}
           for k, f, s in zip(keys, old_family, old_split, strict=True)}
    excluded = {"38f7d300a2ba8c3289af529595566cc3", "093a8d66b89944db9e42aa2321b4f637", "3dc2a8614c4ab1dad9ec9db83a9c9576"}
    blocked = {old[k]["family"] for k in excluded}
    for k in keys:
        old[k]["dev"] = old[k]["split"] == "development" and old[k]["family"] not in blocked
    # The source-only recoverable set has original timestamps, not target values.
    source_clock_ids = set()
    clocks = root.parent / "prepared/clocks"
    if not clocks.exists():
        raise FileNotFoundError("Original clock identity list is required: " + str(clocks))
    with clocks.open() as fp:
        source_clock_ids = {line.split(None, 1)[0] for line in fp}
    if len(source_clock_ids) != 2835:
        raise ValueError("Historical timed chart identity set differs")
    graph = collect.Families()
    # Existing family equivalences stay explicit so changes in representative
    # MD5 do not appear as spurious family changes.
    for k in keys:
        graph.groups.link(k, old[k]["family"])
        for title in {original[k][0], legacy.get(k, [""])[0]}:
            graph.add({"md5": k, "title": title}, "historical_title")
    cfg = collect.config()
    inputs, changed_sources = {}, {}
    for source in cfg["sources"]:
        path = args.metadata / (source["id"] + ".json")
        current = False
        if not path.exists() and args.allow_current:
            path = args.metadata / (source["id"] + ".current.json")
            current = True
        raw = path.read_bytes()
        if not current and sha(raw) != source["sha256"]:
            raise ValueError("Pinned metadata differs: " + source["id"])
        inputs[source["id"]] = sha(raw)
        rows = json.loads(raw)
        if not isinstance(rows, list):
            raise ValueError("Source metadata is not a list: " + source["id"])
        if current:
            changed_sources[source["id"]] = {"expected_sha256": source["sha256"],
                                             "actual_sha256": sha(raw),
                                             "expected_rows": source["rows"], "actual_rows": len(rows)}
        for row in rows:
            graph.add(row, source["id"])
    graph.metadata_links()
    groups = defaultdict(list)
    for k in keys:
        groups[graph.groups.root(k)].append(k)
    changed = []
    for family, members in sorted(groups.items()):
        former = sorted({old[k]["family"] for k in members})
        if len(former) < 2:
            continue
        timed = [k for k in members if k in source_clock_ids]
        dev = [k for k in timed if old[k]["dev"]]
        out = [k for k in timed if not old[k]["dev"]]
        changed.append({"family": family, "members": members,
                        "old_families": former,
                        "titles": {k: original[k][0] for k in members},
                        "timed": timed, "development": dev, "outside": out,
                        "old_assignments": {k: old[k] for k in members},
                        "development_fold_span": [len({old[k][field] for k in dev})
                                                   for field in ("fold", "fold_T1")],
                        "uncertainty": sorted({reason for k in members for reason in graph.uncertain.get(k, ())}),
                        "links": [r for r in graph.links if graph.groups.root(r["md5"]) == family]})
    private = {"schema": "v54-gauge-family-crosswalk-1", "metadata_sha256": inputs,
               "changed_components": changed,
               "crosswalk": [{"md5": k, "new_family": graph.groups.root(k), **old[k]} for k in keys]}
    raw = (json.dumps(private, ensure_ascii=False, indent=2, sort_keys=True)+"\n").encode()
    (root / "family-crosswalk.json").write_bytes(raw)
    report = {"schema": "v54-gauge-family-metadata-audit-1",
              "source": "Historical family equivalences plus source-verified notesroles metadata; changed snapshots are identified separately",
              "historical_catalog": len(keys), "historical_families": len(set(old_family)),
              "timed_charts_available": len(source_clock_ids),
              "merged_components": len(changed),
              "affected_historical_families": sum(len(r["old_families"]) for r in changed),
              "affected_catalog_charts": sum(len(r["members"]) for r in changed),
              "affected_timed_charts": sum(len(r["timed"]) for r in changed),
              "cross_development_outside_components": sum(bool(r["development"] and r["outside"]) for r in changed),
              "cross_development_fold_components": [sum(r["development_fold_span"][i] > 1 for r in changed) for i in (0, 1)],
              "components_with_uncertainty": sum(bool(r["uncertainty"]) for r in changed),
              "link_types": dict(Counter(link["evidence"] for r in changed for link in r["links"])),
              "metadata_sha256": inputs, "private_crosswalk_sha256": sha(raw),
              "changed_sources": changed_sources,
              "code_sha256": sha(Path(__file__).read_bytes()),
              "new_fits": 0, "outside_targets_opened": False, "best_opened": False,
              "status": "Metadata candidates; inspect original source confirmation before changing partitions",
              "limitations": ["Later private raw-family audit is unavailable in this workspace.",
                              "Any changed source is a fresh metadata audit, not a reproduction of the previous family graph.",
                              "Normalized title evidence can be uncertain; the audit does not call every merge a confirmed source identity.",
                              "Historical published errors remain historical; this audit neither recalculates them nor validates a new candidate."]}
    if args.public:
        args.public.parent.mkdir(parents=True, exist_ok=True)
        args.public.write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
