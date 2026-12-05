"""Select persistent development-reference errors before any v55 candidate fit.

All individual references, predictions, BEST records and original BMS stay in
the caller's private directory. Public output contains identities, provenance
and counts, never player rows or per-chart answer/prediction pairs.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

import numpy as np

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
BANDS = [("below5", -1e100, 5), ("5to15", 5, 15),
         ("15to23", 15, 23), ("23to26", 23, 26),
         ("26plus", 26, 1e100)]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, obj):
    data = (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True,
                       allow_nan=False) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() != data:
        raise ValueError("Preserve existing selection: " + str(path))
    path.write_bytes(data)


def main(args):
    private = args.private.resolve()
    if private.is_relative_to(REPO):
        raise ValueError("Originals and row-level evidence must stay outside Git")
    source = args.previous.resolve()
    dataset = source / "dataset-corrected/development.npz"
    assert sha(dataset) == "4b2fd8228400830a07061e106360608ac4e2f9191d9f04d2b0079d2b604463ae"
    with np.load(dataset, allow_pickle=False) as archive:
        d = {key: archive[key] for key in archive.files}
    assert len(d["md"]) == 2023 and len(set(d["family"])) == 1394 and d["dev"].all()
    predictions, baseline_reports = [], []
    for split in (0, 1):
        report_path = REPO / f"v54/gauge/corrected-results/S_split{split}.json"
        report = json.loads(report_path.read_text())
        path = source / "fits-corrected" / report["digest"] / "oof.npz"
        assert sha(path) == report["prediction_sha256"]
        with np.load(path, allow_pickle=False) as archive:
            assert np.array_equal(archive["md"], d["md"])
            predictions.append(archive["pred"])
        baseline_reports.append(sha(report_path))
    errors = np.stack(predictions) - d["Y"]
    mean_error = errors.mean(0)
    product_error = d["S"] - d["Y"]
    picked, families = [], set()
    for band, low, high in BANDS:
        for direction in (-1, 1):
            candidates = []
            for gauge in (0, 1):
                eligible = ((d["Y"][:, gauge] >= low) & (d["Y"][:, gauge] < high)
                            & (errors[:, :, gauge] * direction > 0).all(0)
                            & (product_error[:, gauge] * direction >= .5))
                for i in np.flatnonzero(eligible):
                    if d["family"][i] not in families:
                        candidates.append((-direction * mean_error[i, gauge], str(d["md"][i]), int(i), gauge))
            if not candidates:
                picked.append({"band": band, "direction": direction, "missing": True})
                continue
            _, _, i, gauge = min(candidates)
            families.add(d["family"][i])
            picked.append(dict(index=i, md5=str(d["md"][i]), title=str(d["titles"][i]),
                               family=str(d["family"][i]), gauge=("easy", "hard")[gauge],
                               band=band, direction="under" if direction < 0 else "over",
                               reference=d["Y"][i].tolist(), oof=[p[i].tolist() for p in predictions],
                               deployed_s=d["S"][i].tolist(), TOTAL=float(d["TOTAL"][i])))
    assert len(picked) == len(families) == 10
    sys.path.insert(0, str(REPO / "v53/tabletransfer"))
    from collect_charts import Viewer
    viewer = Viewer()
    charts = private / "representatives/charts"
    charts.mkdir(parents=True, exist_ok=True)
    def original(row):
        path = charts / (row["md5"] + ".bms")
        if path.exists():
            raw = path.read_bytes(); status = "cached"
        else:
            status, raw = viewer.read(row["md5"])
        if raw is not None:
            assert hashlib.md5(raw).hexdigest() == row["md5"]
            if not path.exists():
                path.write_bytes(raw)
            return dict(status="verified", sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
        return dict(status=status)
    with ThreadPoolExecutor(max_workers=3) as pool:
        for row, result in zip(picked, pool.map(original, picked)):
            row["original"] = result
    # Inspect BEST records only for the ten already selected development charts.
    # Their options/device/session conditions are absent from this archive.
    observation = source / "inputs/observations.zip"
    with zipfile.ZipFile(observation) as archive:
        with np.load(io.BytesIO(archive.read("observations.npz")), allow_pickle=False) as data:
            chart_index = {str(md): i for i, md in enumerate(data["md5"])}
            indices, lamps = data["i"], data["lamp"]
            for row in picked:
                use = indices == chart_index[row["md5"]]
                row["best_evidence"] = {"observations": int(use.sum()),
                    "lamp_counts": np.bincount(lamps[use], minlength=6).tolist(),
                    "independent_attempts": False, "device_layout_known": False,
                    "used_as_absolute_target": False}
    # Non-finite unrelated lamp references are represented explicitly as null.
    for row in picked:
        row["reference"] = [value if np.isfinite(value) else None for value in row["reference"]]
    frozen = dict(schema="v55-gauge-representative-selection-1", selected=picked,
        development_sha256=sha(dataset), baseline_report_sha256=baseline_reports,
        best_archive_sha256=sha(observation), new_candidate_fits=0,
        selection="Largest same-sign mean OOF reference error per target band/direction; both OOF splits agree; deployed S error has same sign and magnitude >=0.5; one chart per family",
        selected_used_for="development diagnosis and candidate selection; never independent validation",
        outside808_opened=False)
    write(private / "representatives/selection.json", frozen)
    public = {key: value for key, value in frozen.items() if key != "selected"}
    public["selected"] = [{key: row[key] for key in
        ("md5", "title", "family", "gauge", "band", "direction", "TOTAL", "original")}
        for row in picked]
    public["private_selection_sha256"] = sha(private / "representatives/selection.json")
    public["selected_best_records"] = sum(row["best_evidence"]["observations"] for row in picked)
    public["best_condition_limit"] = "BEST per-player best lamps, not independent attempts; layout/device unknown; reference anchors remain the pinned public recommendation snapshot"
    public["source_sha256"] = sha(Path(__file__))
    write(HERE / "representatives.json", public)
    print(json.dumps({"selected": [(r["title"], r["gauge"], r["direction"], r["band"], r["original"]["status"]) for r in picked],
                      "records": public["selected_best_records"], "candidate_fits": 0}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("previous", type=Path)
    p.add_argument("private", type=Path)
    main(p.parse_args())
