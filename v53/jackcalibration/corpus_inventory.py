"""Inventory existing original charts and label-free native re-input measures.

The measurements describe the frozen original-clock inputs. No current JACK
score, fitted output, title inference, specialist target, or new classifier is
used to choose charts or to define the mechanical distributions.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
FIELDS = (
    "density.key_nps", "density.same_key_rehits_per_s",
    "density.same_key_gap_ms_p10", "density.same_key_gap_ms_p50", "density.same_key_gap_ms_p90",
    "global.motion.adjacent_rehit_head_fraction",
    "global.motion.consecutive_rehit4_head_fraction", "global.motion.regular_rehit4_head_fraction",
    "global.motion.same_chord_pair_fraction", "global.motion.shared_chord_pair_fraction",
)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def describe(values):
    a = np.asarray(values, dtype=float)
    if not len(a) or not np.isfinite(a).all():
        raise ValueError("Missing/nonfinite native observations")
    return dict(charts=len(a), positive=int(np.sum(a > 0)),
        minimum=float(a.min()), p10=float(np.quantile(a, .1)),
        median=float(np.quantile(a, .5)), p90=float(np.quantile(a, .9)),
        p99=float(np.quantile(a, .99)), maximum=float(a.max()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("private", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.out.resolve().is_relative_to(ROOT):
        raise ValueError("Write the inventory into the private workspace first")
    prior = a.private / "notesroles-20261205"
    manifest_path = prior / "manifest.json"
    charts = json.loads(manifest_path.read_bytes())["charts"]
    feature_path = prior / "features/features.npz"
    provenance_path = ROOT / "v53/notesroles/results/features-provenance.json"
    provenance = json.loads(provenance_path.read_bytes())
    if provenance["features_sha256"] != sha(feature_path) or provenance["manifest_sha256"] != sha(manifest_path):
        raise ValueError("Frozen feature/source hashes differ")
    with np.load(feature_path, allow_pickle=False) as f:
        ids = {str(k): i for i, k in enumerate(f["ids"])}
        columns = {str(k): i for i, k in enumerate(f["names"])}
        x = f["x"].copy()
    if len(ids) != len(charts) or {r["md5"] for r in charts} != ids.keys():
        raise ValueError("Original corpus and native matrix IDs differ")
    groups = defaultdict(list)
    levels = defaultdict(Counter)
    for row in charts:
        groups[("all", "all")].append(row["md5"])
        for m in row["tables"]:
            groups[(m["name"], m["band"])].append(row["md5"])
            levels[m["name"]][str(m["level"])] += 1
    measurements = []
    for (table, band), nums in sorted(groups.items()):
        nums = sorted(set(nums))
        subset = [r for r in charts if r["md5"] in set(nums)]
        values = {name: describe([x[ids[md], columns[name]] for md in nums]) for name in FIELDS}
        measurements.append(dict(table=table, band=band, unique_charts=len(nums),
            families=len({r["family"] for r in subset}), measurements=values))
    strategy_path = a.private / "strategy-20261205/cohort.json"
    strategy = json.loads(strategy_path.read_bytes())["charts"]
    known_ids = set(ids)
    added = {r["md5"] for r in strategy} - known_ids
    oj = [r for r in strategy if r.get("table") == "overjoy"]
    result = dict(schema="jackcalibration-existing-corpus-v1", source_manifest_sha256=sha(manifest_path),
        frozen_features_sha256=sha(feature_path), source_decoder_sha256=provenance["extractor_sha256"],
        inventory_code_sha256=sha(__file__), original_charts=len(charts),
        original_families=len({r["family"] for r in charts}),
        table_level_membership_counts={k: dict(v) for k, v in sorted(levels.items())},
        distributions=measurements,
        strategy=dict(charts=len(strategy), additional_unique_md5=len(added),
            combined_unique_md5=len(known_ids | {r["md5"] for r in strategy}),
            overjoy_charts=len(oj), overjoy_levels=dict(Counter(str(r.get("level")) for r in oj)),
            cohort_sha256=sha(strategy_path)),
        definitions={
            "adjacent_rehit_head_fraction": "Share of keyboard heads repeating a lane from the preceding keyboard row; includes one re-input in a two-hit pair.",
            "consecutive_rehit4_head_fraction": "Share of heads at the fourth or later hit of a lane occurring on every consecutive keyboard row. Earlier heads of that run are not included in this fraction.",
            "regular_rehit4_head_fraction": "Share of heads at the fourth or later same-lane hit with equal successive source-time intervals under the existing native tolerance; other lanes may intervene.",
            "same_chord_pair_fraction": "Consecutive keyboard rows with an identical mask containing at least two keys, divided by all consecutive keyboard-row pairs.",
            "same_key_gaps": "Positive successive source-time intervals on each original keyboard lane, pooled over re-inputs, in milliseconds; not measured anatomical recovery.",
            "source": "../notesroles/features.hpp and ../notesroles/extract.cpp; exact source onset equality, original 1234567, native whole-clock density denominator."},
        limitations=["The existing 863-chart corpus was selected for NOTES/DELAY source coverage, not as a representative JACK population.",
            "These are descriptive counters, not independent long-axis labels or a classifier. A zero in one counter does not prove absence of every sustained re-input pattern.",
            "Current JACK score and raw v44 JACK action arrays are not in these distributions. A separate source-array extractor is needed for that diagnostic.",
            "Table memberships overlap; the overall chart count uses unique MD5, and original-song family remains the independent sampling unit."],
        score_used_for_selection=False, fits_performed=0)
    a.out.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    raw = (json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if a.out.exists() and a.out.read_bytes() != raw:
        raise ValueError("Existing inventory differs")
    a.out.write_bytes(raw)
    for row in measurements:
        print(json.dumps(dict(table=row["table"], band=row["band"], charts=row["unique_charts"],
            nps_p50=row["measurements"]["density.key_nps"]["median"],
            adjacent_p50=row["measurements"]["global.motion.adjacent_rehit_head_fraction"]["median"],
            consecutive4_p50=row["measurements"]["global.motion.consecutive_rehit4_head_fraction"]["median"],
            regular4_p50=row["measurements"]["global.motion.regular_rehit4_head_fraction"]["median"],
            regular4_p90=row["measurements"]["global.motion.regular_rehit4_head_fraction"]["p90"])))
    print(json.dumps(result["strategy"]))


if __name__ == "__main__":
    main()
