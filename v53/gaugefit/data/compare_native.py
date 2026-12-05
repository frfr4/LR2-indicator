"""Compare restored S coordinates with original-chart native measurements.

Targets are not read. Row identities and coordinate deltas remain private.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
ARRAYS = ("md", "X", "F", "hand", "sequence", "S", "R", "L", "dev", "catalog_source")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("native", type=Path)
    args = parser.parse_args()
    records = {}
    for name in ("development", "sealed-outside"):
        with np.load(args.dataset / (name + ".npz"), allow_pickle=False) as archive:
            data = {k: archive[k] for k in ARRAYS}
        for i, key in enumerate(data["md"]):
            records[key] = {k: v[:, i] if k in ("X", "F") else v[i] for k, v in data.items()}
    if args.native.suffix == ".jsonl":
        native = [json.loads(line) for line in args.native.read_text().splitlines()]
    else:
        native = json.loads(args.native.read_text())
    raw = []
    skipped = {"missing_original_cohort": 0, "different_condition": 0}
    for row in native:
        key = row["chart"]
        if key not in records:
            skipped["missing_original_cohort"] += 1
            continue
        d = records[key]
        native_total = int(row["total"]) if row["total"] >= 1 else int(row["normal_total"])
        restored_total = int(d["L"][34]) if d["L"][34] >= 1 else int(d["L"][35])
        if row["layout"] != "1234567" or row["rate"] != 1 or native_total != restored_total:
            skipped["different_condition"] += 1
            continue
        x = np.array([row["easy_coordinates"], row["hard_coordinates"]])
        f = np.array([row["easy_cost"], row["hard_cost"]])
        delta = np.abs(x - d["X"])
        raw.append({"md": key, "dev": bool(d["dev"]), "catalog_source": str(d["catalog_source"]),
                    "X_delta": delta, "F_delta": np.abs(f - d["F"]),
                    "hands_delta": float(np.max(np.abs(np.array(row["hands"]).reshape(6, 2, 6, 10) - d["hand"]))),
                    "sequence_delta": float(np.max(np.abs(np.array(row["sequence"]) - d["sequence"]))),
                    "S_delta": np.abs(np.array(row["gauge_unrounded"]) - d["S"]),
                    "R_delta": np.abs(np.array(row["gauge_prior_r"]) - d["R"]),
                    "rank_equal": row["rank"] == d["L"][37],
                    "declared_total_equal": row["total"] == d["L"][34],
                    "display_equal": np.array(row["lamps"]) == np.rint(100 * d["S"]) / 100})
    save = args.dataset / "native-correspondence-private.npz"
    np.savez_compressed(save, **{name: np.array([r[name] for r in raw]) for name in raw[0]})
    report = {"native_sha256": sha(args.native), "private_comparison_sha256": sha(save),
              "native_rows": len(native), "overlap": len(raw), "skipped": skipped, "groups": {}}
    for name in ("all", "timed", "summary"):
        rows = [r for r in raw if name == "all" or r["catalog_source"] == name]
        if not rows:
            continue
        dx = np.array([r["X_delta"] for r in rows])
        ds = np.array([r["S_delta"] for r in rows])
        report["groups"][name] = {
            "charts": len(rows), "development": sum(r["dev"] for r in rows),
            "rank_matches": int(sum(r["rank_equal"] for r in rows)),
            "declared_total_matches": int(sum(r["declared_total_equal"] for r in rows)),
            "effective_total_matches": len(rows),
            "maximum_X_difference": dx.max((0, 2)).tolist(),
            "X_difference_gt_1e_6_charts": (dx.max((1, 2)) > 1e-6).sum().item(),
            "X_columns_difference_gt_1e_6_counts": (dx > 1e-6).sum(0).tolist(),
            "maximum_F_difference": np.array([r["F_delta"] for r in rows]).max((0, 2)).tolist(),
            "maximum_hand_difference": max(r["hands_delta"] for r in rows),
            "maximum_sequence_difference": max(r["sequence_delta"] for r in rows),
            "maximum_S_difference": ds.max(0).tolist(),
            "S_difference_gt_1e_5_charts": (ds.max(1) > 1e-5).sum().item(),
            "display_matches": np.array([r["display_equal"] for r in rows]).sum(0).tolist(),
        }
    (HERE / "native-compatibility.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    brief = {k: {n: v for n, v in value.items() if n != "X_columns_difference_gt_1e_6_counts"} for k, value in report["groups"].items()}
    print(json.dumps({"overlap": len(raw), "skipped": skipped, "groups": brief}, indent=2))


if __name__ == "__main__":
    main()
