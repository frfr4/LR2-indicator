"""Compare every frozen split and group, without reading sealed outside targets."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "v54/gauge"))
from train_corrected import load_development
from evaluation import masks, denominators, measure, gate, errors


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def predictions(report, directory, md):
    path = directory / report["digest"] / "oof.npz"
    if sha(path) != report["prediction_sha256"]:
        raise ValueError("Prediction file changed")
    with np.load(path, allow_pickle=False) as data:
        if not np.array_equal(data["md"], md):
            raise ValueError("Prediction identities changed")
        return data["pred"]


def main(args):
    protocol = json.loads((HERE / "protocol.json").read_text())
    d = load_development(args.previous / "dataset-corrected/development.npz")
    assert sha(args.previous / "dataset-corrected/development.npz") == protocol["development_sha256"]
    result = dict(schema="v55-gauge-candidate-comparison-1", name=args.name,
        protocol_sha256=sha(HERE / "protocol.json"), evaluation_sha256=sha(Path(__file__).with_name("evaluation.py")),
        development_charts=2023, development_families=1394, splits={}, outside808_opened=False,
        new_fits_in_analysis=0, product_coefficients_changed=False)
    if args.candidate_protocol:
        specification = json.loads(args.candidate_protocol.read_text())
        assert specification["base_protocol_sha256"] == result["protocol_sha256"]
        assert specification["candidate"] == args.name
        result["adaptive_protocol_sha256"] = sha(args.candidate_protocol)
    for split in (0, 1):
        old_report = json.loads((REPO / f"v54/gauge/corrected-results/S_split{split}.json").read_text())
        expected = predictions(old_report, args.previous / "fits-corrected", d["md"])
        base_report = json.loads((HERE / "results" / f"S_split{split}.json").read_text())
        base = predictions(base_report, args.private / "fits", d["md"])
        if not np.array_equal(base, expected):
            raise ValueError("Fresh baseline OOF does not exactly reproduce corrected S")
        fixed = masks(d["Y"], expected)
        assert denominators(fixed, d["family"]) == protocol["frozen_denominators"][str(split)]
        cand_path = HERE / "results" / f"{args.name}_split{split}.json"
        cand_report = json.loads(cand_path.read_text())
        candidate = predictions(cand_report, args.private / "fits", d["md"])
        baseline_metrics = measure(base, d["md"], d["Y"], d["md"], d["family"], fixed)
        candidate_metrics = measure(candidate, d["md"], d["Y"], d["md"], d["family"], fixed)
        delta = np.abs(errors(candidate, d["Y"])) - np.abs(errors(base, d["Y"]))
        result["splits"][str(split)] = dict(baseline=baseline_metrics, candidate=candidate_metrics,
            gate=gate(candidate_metrics, baseline_metrics, protocol["gate"]["epsilon"]),
            maximum_individual_absolute_error_increase=[float(np.nanmax(delta[:, j])) for j in (0, 1, 2)],
            candidate_report_sha256=sha(cand_path), baseline_refit_exact=True)
    result["development_gate_passed"] = all(row["gate"]["passed"] for row in result["splits"].values())
    result["decision"] = "eligible_for_frozen_later_checks" if result["development_gate_passed"] else "rejected_keep_v54_S_gauge"
    result["mean_mae"] = {name: float(np.mean([v["candidate"][name]["all"]["mae"] for v in result["splits"].values()])) for name in ("easy", "hard", "gap")}
    result["baseline_mean_mae"] = {name: float(np.mean([v["baseline"][name]["all"]["mae"] for v in result["splits"].values()])) for name in ("easy", "hard", "gap")}
    destination = HERE / "results" / f"{args.name}_comparison.json"
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)+"\n")
    print(json.dumps({"candidate": args.name, "mean_mae": result["mean_mae"],
                      "gate": result["development_gate_passed"],
                      "failed_checks": {k: len(v["gate"]["failures"]) for k, v in result["splits"].items()}}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("previous", type=Path)
    p.add_argument("private", type=Path)
    p.add_argument("--name", required=True)
    p.add_argument("--candidate-protocol", type=Path)
    main(p.parse_args())
