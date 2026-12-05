"""Count completed lamp fits in this continuation from private event ledgers."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("private", type=Path, help="Parent containing fits and fits-corrected")
    args = p.parse_args()
    total, by_cohort, rows = Counter(), defaultdict(Counter), []
    known = set()
    for cohort, results, fits in (("historical_reproduction", HERE / "results", args.private / "fits"),
                                  ("corrected_development", HERE / "corrected-results", args.private / "fits-corrected")):
        for path in sorted(results.glob("*_split*.json")):
            report = json.loads(path.read_bytes())
            digest = report["digest"]
            if digest in known:
                raise ValueError("Duplicate execution digest in public results")
            known.add(digest)
            root = fits / digest
            assert sha(root / "oof.npz") == report["prediction_sha256"]
            events = json.loads((root / "fit-events.json").read_bytes())
            counts = Counter()
            for event in events:
                counts[event["role"]] += event["lamp_fits"]
            assert sum(counts.values()) == report["cumulative_executed_lamp_fits_including_R"]
            total.update(counts)
            by_cohort[cohort].update(counts)
            rows.append([cohort, report["model"], report["repeat"],
                         counts["S_reproduction"], counts["R_reproduction"], counts["candidate"],
                         sum(counts.values()), digest, sha(root / "fit-events.json"), sha(path)])
    output = io.StringIO()
    csv.writer(output, delimiter="\t", lineterminator="\n").writerows([
        ["cohort", "model", "split", "S_reproduction_lamp_fits", "R_reproduction_lamp_fits",
         "candidate_lamp_fits", "total_actual_lamp_fits", "checkpoint_digest", "fit_events_sha256", "result_sha256"], *rows])
    (HERE / "fit-ledger.tsv").write_text(output.getvalue())
    report = {"schema": "v54-gauge-fit-execution-1", "completed_configuration_split_executions": len(rows),
              "actual_lamp_fits_by_role": dict(total), "by_cohort": {k: dict(v) for k, v in by_cohort.items()},
              "total_actual_lamp_fits": sum(total.values()),
              "candidate_hypotheses": 1, "prespecified_physical_resolutions": [32, 64],
              "repeated_development_splits": 2, "folds_per_split": 5, "gauges_per_fold": 2,
              "outside_accuracy_evaluations": 0, "BEST_accuracy_evaluations": 0,
              "new_product_gauge_coefficients": 0,
              "counting": "One completed learn() call per lamp; cached shared R solves counted once; responses, IRLS iterations and uncertainty resamples are not fits",
              "auxiliary_note": "Player observations were used only to rebuild development-fold auxiliary targets, not as a new BEST evaluation",
              "source_sha256": sha(Path(__file__))}
    (HERE / "execution.json").write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
