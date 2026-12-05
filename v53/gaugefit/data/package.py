"""Seal the historical outside families and expose restored development inputs.

All row-level data, original targets, player-derived labels and baseline scores
are written only to the private destination. Public output is schema, counts,
reproduction checks and SHA-256 provenance.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
V53 = REPO / "v53"
sys.path.insert(0, str(V53 / "fingering"))
from search import design
from fit_s import MODEL


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_gzip(path):
    with gzip.open(path, "rt") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def encode(d):
    features = [design(d, j, MODEL) for j in (0, 1)]
    x = np.stack([f[0] for f in features])
    weight = np.stack([f[1] for f in features])
    assert x.shape == (2, len(d["md"]), 163)
    assert np.isfinite(x).all()
    return x, weight


def score(d, x, source, destination):
    header = source / "LR2/chart_radar"
    binary = destination / "score-coordinates"
    cpp = HERE / "score_coordinates.cpp"
    subprocess.run(["c++", "-std=c++17", "-O2", "-I" + str(header),
                    "-I" + str(source / "dep/sqlite"), str(cpp),
                    "-l:libsqlite3.so.0", "-o", str(binary)], check=True)
    request = destination / "coordinates.tsv"
    with request.open("w") as f:
        for i, key in enumerate(d["md"]):
            values = np.r_[x[0, i], x[1, i], d["F"][0, i], d["F"][1, i]]
            f.write(str(key) + "\t" + "\t".join(format(v, ".17g") for v in values) + "\n")
    result = destination / "compiled-baseline.tsv"
    with request.open("rb") as f, result.open("wb") as target:
        subprocess.run([binary], stdin=f, stdout=target, check=True)
    values = np.loadtxt(result, usecols=range(1, 10))
    assert np.array_equal(np.loadtxt(result, usecols=0, dtype=str), d["md"])
    assert np.isfinite(values).all()
    return values


def native_comparison(d, x, path):
    index = {key: i for i, key in enumerate(d["md"])}
    groups = {name: [] for name in ("easy_coordinates", "hard_coordinates", "easy_cost", "hard_cost", "hands", "sequence")}
    pairs = 0
    with path.open() as f:
        rows = json.load(f) if path.suffix == ".json" else [json.loads(line) for line in f]
        for row in rows:
            if row["chart"] not in index or row["layout"] != "1234567" or row["rate"] != 1:
                continue
            i = index[row["chart"]]
            actual = int(row["total"]) if row["total"] >= 1 else int(row["normal_total"])
            restored = int(d["L"][i, 34]) if d["L"][i, 34] >= 1 else int(d["L"][i, 35])
            if actual != restored:
                continue
            expected = dict(easy_coordinates=x[0, i], hard_coordinates=x[1, i],
                            easy_cost=d["F"][0, i], hard_cost=d["F"][1, i],
                            hands=d["hand"][i].reshape(12, 6, 10), sequence=d["sequence"][i])
            for name, array in expected.items():
                groups[name].append(float(np.max(np.abs(np.asarray(row[name]) - array))))
            pairs += 1
    return {"pairs": pairs, "source_sha256": sha(path), "maximum_absolute_difference":
            {name: max(values) if values else None for name, values in groups.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--native", type=Path)
    parser.add_argument("--skip-auxiliary", action="store_true")
    args = parser.parse_args()
    prepared, source, destination = (p.resolve() for p in (args.prepared, args.source, args.destination))
    if REPO == destination or REPO in destination.parents:
        raise ValueError("Row-level data must remain outside the public repository")
    os.umask(0o077)
    destination.mkdir(parents=True, exist_ok=True)
    with np.load(prepared / "s_inputs.npz", allow_pickle=False) as a:
        d = {k: a[k] for k in a.files}
    x, weight = encode(d)
    baseline = score(d, x, source, destination)
    summaries = {r["md5"]: r for r in read_gzip(V53 / "fingering/results/layout_summary.tsv.gz")}
    with gzip.open(V53 / "fingering/results/charts-v53s.tsv.gz", "rt") as f:
        catalog = {r[0]: r for r in csv.reader(f, delimiter="\t")}
    s_archive = np.array([[float(summaries[k]["S_easy"]), float(summaries[k]["S_hard"])] for k in d["md"]])
    row_arrays = {k: d[k] for k in ("md", "titles", "family", "Y", "pop", "dev", "fold", "L", "hand", "R", "radar", "split", "trace", "sequence")}
    row_arrays["R_archived"] = row_arrays["R"]
    row_arrays["R"] = baseline[:, :2]
    row_arrays["S"] = baseline[:, 2:4]
    row_arrays["S_archived"] = s_archive
    row_arrays["S_components"] = baseline[:, 4:]
    row_arrays["timed_index"] = np.arange(len(d["md"]))
    row_arrays["universe_index"] = np.flatnonzero(d["T"])
    row_arrays["catalog_source"] = np.array([catalog[k][-1] for k in d["md"]])
    numeric_meta = ["TOTAL", "default", "low_rec_pct", "hard_poor", "repeat_bpm16", "effective_keys_per_s", "kb_span_pct", "controller_span_pct"]
    for name in numeric_meta:
        row_arrays[name] = np.array([float(summaries[k][name]) if summaries[k][name] not in ("", "NA") else np.nan for k in d["md"]])
    axis_one_arrays = {"X": x, "Z": d["Z"], "F": d["F"]}
    shared = {"m": d["m"], "S_input_weight": weight,
              "gauge_order": np.array(["EASY", "HARD"]),
              "hand_layouts": np.array(["1234567", "7654321", "1357246", "6427531", "1324657", "7564231"]),
              "hand_devices": np.array(["keyboard", "controller"]),
              "hand_moments": np.array(["Mean", "Fourth", "Eighth", "Peak", "Ending", "Suffix"]),
              "hand_channels": np.array(["Rate", "Return", "Separate", "Pivot", "Turn", "Chord", "Skew", "Wheel", "Effort", "Endurance"])}
    dev = d["dev"]
    assert dev.sum() == 2027 and (~dev).sum() == 808
    assert not set(d["family"][dev]) & set(d["family"][~dev])
    assert (np.isfinite(d["Y"][dev]).sum(0) == [991, 981]).all()
    assert (np.isfinite(d["Y"][~dev]).sum(0) == [258, 255]).all()
    counts, products = {}, {}
    for name, mask in [("development", dev), ("sealed-outside", ~dev)]:
        data = {k: v[mask] for k, v in row_arrays.items()}
        data.update({k: v[:, mask] for k, v in axis_one_arrays.items()})
        data.update(shared)
        target = destination / (name + ".npz")
        np.savez_compressed(target, **data)
        products[target.name] = sha(target)
        counts[name] = {"charts": int(mask.sum()), "families": len(set(d["family"][mask])),
                        "reference_targets": np.isfinite(d["Y"][mask]).sum(0).tolist(),
                        "paired_reference_targets": int(np.isfinite(d["Y"][mask]).all(1).sum()),
                        "catalog_timed": int((row_arrays["catalog_source"][mask] == "timed").sum())}
    aux_counts = {}
    if not args.skip_auxiliary:
        for fold in range(-1, 5):
            with np.load(prepared / f"s_aux_{fold}.npz", allow_pickle=False) as a:
                auxiliary = {k: a[k][dev] for k in a.files}
            assert all(np.isnan(a[~(d["fold"][dev] != fold), 0]).all() for a in auxiliary.values())
            target = destination / f"aux_{fold}.npz"
            np.savez_compressed(target, **auxiliary, md=d["md"][dev])
            products[target.name] = sha(target)
            aux_counts[str(fold)] = {k: int(np.isfinite(v[:, 0]).sum()) for k, v in auxiliary.items()}
    check = {
        "raw_input_sha256": {p.name: sha(p) for p in [prepared / n for n in ("universe.tsv", "entries.json", "mapping.json", "observations.zip")]},
        "prepared_sha256": {n: sha(prepared / n) for n in ("clocks", "rich.tsv", "rtrace.tsv", "s_hands.tsv", "sequence_s.tsv", "s_inputs.npz")},
        "products_sha256": products, "cohort": counts, "auxiliary_training_labels": aux_counts,
        "compiled_S_versus_archived_S": {
            "display_matches": np.sum(np.rint(baseline[:, 2:4] * 100) == np.rint(s_archive * 100), axis=0).tolist(),
            "max_absolute_difference": np.max(np.abs(baseline[:, 2:4] - s_archive), axis=0).tolist(),
        },
        "outside_policy": "Historical outside families; sealed during this selection, not a new untouched test.",
        "split_policy": "Original family split and SHA256(family) modulo 5; repeated hands/layouts are features of one chart.",
    }
    if args.native:
        check["native_comparison"] = native_comparison(d, x, args.native)
    (destination / "manifest.json").write_text(json.dumps(check, indent=2, sort_keys=True) + "\n")
    (HERE / "restoration.json").write_text(json.dumps(check, indent=2, sort_keys=True) + "\n")
    schema = {"row_arrays": {k: {"shape": list(v.shape[1:]), "dtype": str(v.dtype)} for k, v in row_arrays.items()},
              "gauge_row_arrays": {k: {"shape": [2, "N", *v.shape[2:]], "dtype": str(v.dtype)} for k, v in axis_one_arrays.items()},
              "shared_arrays": {k: {"shape": list(v.shape), "dtype": str(v.dtype)} for k, v in shared.items()},
              "auxiliary_arrays": {"easy": "[N,4]: target, records, information, slope", "hard": "[N,4]: target, records, information, slope"},
              "compiled_baseline_components": ["easy_stars", "hard_stars", "easy_neutral", "hard_neutral", "easy_recovery_advantage"],
              "X_columns": {"0:73": "conversion::Input easy/hard coordinates", "73:103": "log1p 12-layout-device mean, three gauge-specific moments x 10 channels", "103:109": "log1p minimum Effort/Endurance, same moments", "109:115": "log1p maximum Effort/Endurance, same moments", "115:151": "log1p sequence: EASY phases 3,4,5; HARD phases 0,1,2", "151:163": "log1p sequence phase3-phase1 for EASY; phase2-phase0 for HARD"}}
    (HERE / "schema.json").write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"destination": str(destination), "cohort": counts, "native_comparison": check.get("native_comparison"), "compiled_S_versus_archived_S": check["compiled_S_versus_archived_S"]}, indent=2))


if __name__ == "__main__":
    main()
