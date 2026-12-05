"""Publish six named physical aggregates from the frozen NPS matching audit.

For each difficulty table, take the frozen pair with smallest relative NPS
difference, breaking ties by its sorted MD5 tuple. Output the two charts in MD5
order. Private source-side identities, targets, predictions, S values, analyst
judgments, paths, family IDs, and original note traces are never exported.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
TABLES = ("insane", "satellite", "stella")
MOTION = (
    "width1_fraction", "width2_fraction", "width3plus_fraction",
    "js21_pair_fraction", "hs31_pair_fraction",
    "double_disjoint_pair_fraction", "double_uniform_triple_fraction",
)
INTENSITY = ("key_nps", "row_gap_ms_p50", "same_key_gap_ms_p50")
COLUMNS = ("table", "band", "md5", "title", "key_nps", *MOTION,
           "row_gap_ms_p50", "same_key_gap_ms_p50")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def packed(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def close(a, b):
    if not math.isfinite(float(a)) or not math.isfinite(float(b)) or not math.isclose(float(a), float(b), rel_tol=1.e-12, abs_tol=1.e-12):
        raise ValueError("Frozen measurement value differs")


def write_immutable(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() != raw:
        raise ValueError("Existing published measurement snapshot differs: " + str(path))
    path.write_bytes(raw)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("private_root", type=Path)
    p.add_argument("--pairs", type=Path)
    p.add_argument("--features-provenance", type=Path, default=HERE / "results/features-provenance.json")
    p.add_argument("--confirm", type=Path, default=HERE / "results/confirm.json")
    p.add_argument("--out", type=Path, default=HERE / "results/real-chart-measurements")
    a = p.parse_args()
    root = a.private_root.resolve()
    pair_path = a.pairs or root / "fits/evaluation/nps-pairs.json"
    pairs = json.loads(pair_path.read_bytes())
    state = json.loads((pair_path.parent / "state.json").read_bytes())
    if state.get("pairs_sha256") != sha(pair_path):
        raise ValueError("Matching audit is not the frozen evaluated snapshot")
    provenance = json.loads(a.features_provenance.read_bytes())
    feature_path = root / "features/features.npz"
    if provenance["features_sha256"] != sha(feature_path):
        raise ValueError("Frozen native feature matrix changed")
    manifest_path = root / "manifest.json"
    if provenance["manifest_sha256"] != sha(manifest_path):
        raise ValueError("Source manifest and feature provenance differ")
    manifest = {r["md5"]: r for r in json.loads(manifest_path.read_bytes())["charts"]}
    ledger_path = root / "features/cache-ledger.json"
    ledger = json.loads(ledger_path.read_bytes())
    args_hash = hashlib.sha256(json.dumps(provenance["phrase_arguments"]).encode()).hexdigest()[:12]
    native = root / "features/native" / (provenance["extractor_sha256"] + "-" + args_hash)
    import numpy as np
    with np.load(feature_path, allow_pickle=False) as f:
        ids = {str(md): i for i, md in enumerate(f["ids"])}
        names = {str(name): i for i, name in enumerate(f["names"])}
        matrix = f["x"].copy()
    source_config = json.loads((HERE / "sources.json").read_bytes())
    sources = {r["id"]: r for r in source_config["sources"] if r["kind"] == "difficulty"}
    output, selected_pairs, verified_caches = [], [], {}
    source_references = []
    for table in TABLES:
        available = [r for r in pairs["pairs"] if r["table"] == table]
        if not available:
            raise ValueError("No frozen density-matched pair for " + table)
        pair = min(available, key=lambda r: (r["relative_difference"], tuple(sorted((r["notes_md5"], r["delay_md5"])))))
        md5s = sorted((pair["notes_md5"], pair["delay_md5"]))
        if len(set(md5s)) != 2 or pair["notes_family"] == pair["delay_family"]:
            raise ValueError("Matching pair reuses an original chart or family")
        selected_pairs.append({"table": table, "band": pair["band"], "sorted_md5": md5s})
        source_path = root / "sources" / (table + ".json")
        if sha(source_path) != sources[table]["sha256"]:
            raise ValueError("Public title/table source snapshot changed")
        public_rows = {r["md5"].lower(): r for r in json.loads(source_path.read_bytes())}
        source_references.append({"table": table, "page_url": sources[table]["page_url"],
            "data_url": sources[table]["data_url"], "data_sha256": sources[table]["sha256"]})
        expected_nps = {pair["notes_md5"]: pair["notes_key_nps"], pair["delay_md5"]: pair["delay_key_nps"]}
        measured_nps = []
        for md in md5s:
            meta = manifest[md]
            if not any(t["name"] == table and t["band"] == pair["band"] for t in meta["tables"]):
                raise ValueError("Pair and frozen source membership differ")
            cache = native / (md + ".jsonl.gz")
            cache_sha = sha(cache)
            if cache_sha != ledger[md]["cache_sha256"]:
                raise ValueError("Native cache bytes changed")
            verified_caches[md] = cache_sha
            chart = None
            with gzip.open(cache, "rt") as stream:
                for line in stream:
                    # Read only the whitelisted physical fields of the chart
                    # record. Native S and all layout/model fields are unused.
                    if '"type":"chart"' not in line:
                        continue
                    record = json.loads(line)
                    if chart is not None or record["md5"] != md or record["rate"] != 1:
                        raise ValueError("Unexpected native chart record")
                    chart = {k: record[k] for k in ("time_start_s", "time_end_s", "counts", "role", "intensity")}
            if chart is None:
                raise ValueError("Missing native whole-chart observation")
            duration = chart["time_end_s"] - chart["time_start_s"]
            if duration <= 0:
                raise ValueError("Invalid native whole-clock denominator")
            close(chart["intensity"]["key_nps"], chart["counts"]["key_heads"] / duration)
            close(chart["intensity"]["key_nps"], expected_nps[md])
            row = {"table": table, "band": pair["band"], "md5": md, "title": public_rows[md]["title"]}
            for name in MOTION:
                value = float(chart["role"][name])
                if not 0 <= value <= 1:
                    raise ValueError("Structural fraction outside [0,1]")
                close(value, matrix[ids[md], names["global.motion." + name]])
                row[name] = value
            for name in INTENSITY:
                value = float(chart["intensity"][name])
                close(value, matrix[ids[md], names["density." + name]])
                row[name] = value
            close(sum(row[n] for n in ("width1_fraction", "width2_fraction", "width3plus_fraction")), 1.)
            measured_nps.append(row["key_nps"])
            if set(row) != set(COLUMNS):
                raise ValueError("Unexpected public row field")
            output.append(row)
        close(max(measured_nps) / min(measured_nps) - 1., pair["relative_difference"])
    if len(output) != 6 or len({r["md5"] for r in output}) != 6:
        raise ValueError("Expected six distinct named chart examples")
    sample_bytes = packed(selected_pairs)
    definitions = {
        "clock": "Native original-rate rows32 whole-chart observation. Duration is time_end_s - time_start_s: first decoded onset through last decoded onset plus the median recent positive key-row interval, extended to the latest LN release if later. Rests and STOP time inside that span remain included; leading silence before the first decoded onset and BGM tail are not included.",
        "key_nps": "Decoded keyboard heads / that native whole-clock duration. LN heads count once; releases and scratch heads do not count as keyboard heads. This is not active-section or peak NPS.",
        "row_basis": "Exact native onset equality only, in original 1234567. Fractions describe keyboard-head rows; scratch-only rows are not width observations, and held lanes do not increase head width. Distinct nearby timestamps remain distinct.",
        "width1_fraction": "Fraction of keyboard-head rows containing exactly one key.",
        "width2_fraction": "Fraction of keyboard-head rows containing exactly two keys.",
        "width3plus_fraction": "Fraction of keyboard-head rows containing three or more keys.",
        "js21_pair_fraction": "Among all consecutive keyboard-row pairs, fraction whose head widths alternate 1 and 2; shared keys are permitted. A structural count, not a chart-role judgment.",
        "hs31_pair_fraction": "Among all consecutive keyboard-row pairs, fraction whose head widths alternate 1 and at least 3; shared keys are permitted. A structural count, not a chart-role judgment.",
        "double_disjoint_pair_fraction": "Among all consecutive keyboard-row pairs, fraction that are two-key to two-key with no shared key.",
        "double_uniform_triple_fraction": "Among all consecutive keyboard-row triples, fraction with width 2 in every row and equal positive successive intervals under native relative tolerance 1e-7. Disjointness is not required.",
        "row_gap_ms_p50": "Linearly interpolated median positive time difference between consecutive keyboard-head rows, in milliseconds; includes source rests.",
        "same_key_gap_ms_p50": "Linearly interpolated median positive interval between successive heads on the same original key, pooled over keys. This is a same-key interval, not measured anatomical finger-return time."
    }
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(output)
    tsv = buffer.getvalue().encode()
    payload = {"schema": "notesroles-public-real-chart-measurements-v1", "rows": output,
        "selection": {"reference": "confirm.json#/density_matched_pairs", "implementation": "../evaluate.py::nps_pairs",
            "rule": "Within each table's frozen matching audit, choose the smallest relative_difference; ties use the lexicographically sorted MD5 pair. Publish each pair's charts in MD5 order, without pair-side identities.",
            "model_or_S_used_for_selection": False, "fit_count": 0},
        "definitions": definitions, "definition_sources": ["../features.hpp", "../extract.cpp", "confirm.json"],
        "public_title_sources": source_references,
        "validation": {"charts": 6, "cache_hashes_verified": 6, "native_values_matched_to_frozen_features": 60,
            "whole_clock_nps_denominators_verified": 6, "matched_pair_ratios_verified": 3,
            "export_contains_targets_or_analyst_judgments": False, "export_contains_private_paths_or_event_traces": False},
        "hashes": {"frozen_matching_audit_sha256": sha(pair_path), "frozen_id": pairs["frozen_id"],
            "sample_sha256": hashlib.sha256(sample_bytes).hexdigest(), "generator_sha256": sha(__file__),
            "manifest_sha256": sha(manifest_path), "features_sha256": sha(feature_path),
            "features_provenance_sha256": sha(a.features_provenance), "native_cache_ledger_sha256": sha(ledger_path),
            "native_extractor_sha256": provenance["extractor_sha256"], "native_cache_sha256_by_md5": verified_caches,
            "matching_protocol_sha256": sha(a.confirm), "tsv_sha256": hashlib.sha256(tsv).hexdigest()}}
    write_immutable(a.out.with_suffix(".json"), packed(payload))
    write_immutable(a.out.with_suffix(".tsv"), tsv)
    print(json.dumps({"charts": 6, "tables": list(TABLES), "fit_count": 0,
        "json_sha256": sha(a.out.with_suffix(".json")), "tsv_sha256": sha(a.out.with_suffix(".tsv"))}))


if __name__ == "__main__":
    main()
