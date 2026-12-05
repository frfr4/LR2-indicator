"""Apply the unchanged development gate to corrected-family precision runs."""
import argparse
import csv
import io
import json
from pathlib import Path
import sys
import numpy as np

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from train_corrected import load_development
sys.path.insert(0, str(REPO / "v53/gaugefit"))
from train import evaluate, sha
from analyze import gate, band_rows, paired_uncertainty


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dataset", type=Path)
    p.add_argument("fits", type=Path)
    p.add_argument("--names", nargs="+", required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    d = load_development(args.dataset / "development.npz")
    protocol = json.loads((HERE / "corrected-protocol.json").read_bytes())
    observed, metrics, fit_reports, bands = {}, {}, {}, []
    for name in ["S", *args.names]:
        observed[name], metrics[name], fit_reports[name] = [], [], []
        for split in (0, 1):
            path = HERE / "corrected-results" / f"{name}_split{split}.json"
            result = json.loads(path.read_bytes())
            assert result["data_sha256"] == sha(args.dataset / "development.npz")
            if name != "S":
                assert result["strength"] == protocol["physical_resolution"]["strength"]
            pred_path = args.fits / result["digest"] / "oof.npz"
            assert sha(pred_path) == result["prediction_sha256"]
            with np.load(pred_path, allow_pickle=False) as z:
                assert np.array_equal(z["md"], d["md"])
                pred = z["pred"]
            score = evaluate(pred, d["Y"], d["family"])
            assert score == result["metrics"]
            observed[name].append(pred)
            metrics[name].append(score)
            fit_reports[name].append(sha(path))
            bands.extend(band_rows(name, split, pred, d["Y"], d))
    candidates = {}
    for name in args.names:
        candidates[name] = {
            "metrics": metrics[name],
            "mean_mae": {g: float(np.mean([m[g]["mae"] for m in metrics[name]]))
                         for g in ("easy", "hard", "gap")},
            "strict_hits_across_splits": sum(m[g]["strict"] for m in metrics[name] for g in ("easy", "hard")),
            "development_gate": gate(metrics[name], metrics["S"]),
            "uncertainty": paired_uncertainty(observed["S"], observed[name], d["Y"], d["family"])}
    complete = set(args.names) == {"BI050P32", "BI050P64"}
    passed = complete and all(r["development_gate"]["passed"] for r in candidates.values())
    report = {
        "schema": "v54-gauge-corrected-precision-comparison-1",
        "development_charts": len(d["md"]), "development_families": len(set(d["family"])),
        "reference_targets": np.isfinite(d["Y"]).sum(0).tolist(),
        "baseline": metrics["S"],
        "baseline_mean_mae": {g: float(np.mean([m[g]["mae"] for m in metrics["S"]]))
                              for g in ("easy", "hard", "gap")},
        "baseline_strict_hits_across_splits": sum(m[g]["strict"] for m in metrics["S"] for g in ("easy", "hard")),
        "candidates": candidates, "both_prespecified_precisions_complete": complete,
        "both_prespecified_precisions_passed": passed,
        "outside_targets_opened": False, "new_fits_in_analysis": 0,
        "decision": "eligible_for_frozen_outside_evaluation" if passed else (
            "rejected_development_keep_deployed_S_gauge" if complete else "intermediate_no_adoption"),
        "report_sha256": fit_reports, "protocol_sha256": sha(HERE / "corrected-protocol.json"),
        "uncertainty_note": "2000 family bootstrap resamples conditional on fitted models; two repeated folds are not independent chart samples"}
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
    out = io.StringIO()
    csv.writer(out, delimiter="\t", lineterminator="\n").writerows([
        ["model", "split", "gauge", "band", "charts", "families", "mae", "p90", "strict_hits", "strict_eligible"], *bands])
    args.output.with_suffix(".bands.tsv").write_text(out.getvalue())
    print(json.dumps({"decision": report["decision"], "baseline": report["baseline_mean_mae"],
                      "candidates": {name: {k: r[k] for k in ("mean_mae", "strict_hits_across_splits", "development_gate")}
                                     for name, r in candidates.items()}}, indent=2))


if __name__ == "__main__":
    main()
