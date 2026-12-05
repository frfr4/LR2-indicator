"""Cross-check representative clocks against decoded originals, without labels.

This reads only research measurements and the frozen public v54 catalogue.
It does not open human annotations, clear targets or fitted checkpoints.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parent


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main(private: Path):
    private = private.resolve()
    if private.is_relative_to(REPO):
        raise ValueError("Private original measurements must remain outside Git")
    manifest = json.loads((HERE / "notes/representatives.json").read_bytes())
    ids = {r["md5"] for r in manifest["originals"]}
    assert len(ids) == 8
    for row in manifest["originals"]:
        raw = (private / "charts" / (row["md5"] + ".bms")).read_bytes()
        assert hashlib.md5(raw).hexdigest() == row["md5"]
        assert sha(raw) == row["sha256"]
    clocks_raw = gzip.decompress((private / "clock-features.jsonl.gz").read_bytes())
    matrix_raw = gzip.decompress((private / "matrix-features.jsonl.gz").read_bytes())
    clock_rows = [json.loads(line) for line in clocks_raw.splitlines()]
    matrix_rows = [json.loads(line) for line in matrix_raw.splitlines()]
    clock = {(r["id"], r["device"]): r for r in clock_rows if r["id"] in ids}
    native = {(r["case"], r["device"]): r for r in matrix_rows
              if r["kind"] == "representative" and r["layout"] == "1234567"
              and r["rate"] == 1.0}
    assert len(native) == 16 and set(clock) <= set(native)
    catalog_raw = gzip.decompress((REPO / "v54/results/charts-v54.tsv.gz").read_bytes())
    catalog = {r[0]: np.asarray(r[1:9], float) for line in catalog_raw.decode().splitlines()
               if (r := line.split("\t"))}
    feature_delta, score_delta = [], []
    same_row_count, same_device_native = [], []
    for key in sorted(clock):
        a, b = clock[key], native[key]
        x, y = np.asarray(a["features"]), np.asarray(b["features"])
        assert x.shape == y.shape == (60,)
        assert np.isfinite(x).all() and np.isfinite(y).all()
        feature_delta.extend(np.abs(x-y).tolist())
        same_row_count.append(a["rows"] == b["rows"])
    for key, row in native.items():
        if key[0] in catalog:
            score_delta.extend(np.abs(np.asarray(row["baseline"])-catalog[key[0]]).tolist())
    for md in sorted(ids):
        a, b = native[(md, "keyboard")], native[(md, "controller")]
        same_device_native.append(a["baseline"] == b["baseline"] and a["lamps"] == b["lamps"])
    report = {
        "schema": "v55-representative-input-crosscheck-1",
        "code_sha256": sha(Path(__file__).read_bytes()),
        "scope": "Eight original representatives, source layout and original speed; no role labels or clear targets read",
        "original_checksums_verified": len(ids),
        "clock_and_catalogue_comparable_charts": len({key[0] for key in clock}),
        "representatives_missing_from_historical_clock_archive": len(ids-{key[0] for key in clock}),
        "representatives_missing_from_v54_catalogue": len(ids-set(catalog)),
        "missing_scope": "Three real-motion preservation contrasts are outside the historical clock/catalogue snapshots; their fresh decoded matrix remains included in physical tests.",
        "device_feature_pairs": len(clock),
        "feature_values_compared": len(feature_delta),
        "clock_to_original_feature_max_absolute_difference": max(feature_delta),
        "clock_to_original_features_exact": all(v == 0 for v in feature_delta),
        "original_row_counts_equal": all(same_row_count),
        "native_to_catalogue_display_values_compared_including_device_duplicates": len(score_delta),
        "native_to_catalogue_display_max_absolute_difference": max(score_delta),
        "native_to_catalogue_display_exact": all(v == 0 for v in score_delta),
        "native_score_is_same_product_output_for_both_feature_devices": all(same_device_native),
        "unique_native_to_catalogue_chart_axis_pairs": len(ids & set(catalog)) * 8,
        "clock_feature_sha256": sha(clocks_raw),
        "matrix_feature_sha256": sha(matrix_raw),
        "catalogue_sha256": sha(catalog_raw),
        "new_fits": 0,
        "new_human_evaluations": 0,
        "product_integration_performed": False,
    }
    (HERE / "notes-input-crosscheck.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("private", type=Path)
    main(cli.parse_args().private)
