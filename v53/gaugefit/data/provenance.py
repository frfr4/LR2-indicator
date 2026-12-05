"""Publish only hashes identifying the restored inputs and calculation source."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    args = parser.parse_args()
    checkpoint = args.prepared / "prepare-checkpoint.json"
    state = json.loads(checkpoint.read_text())
    paths = [
        "v53/workspace/verify_inputs.py", "v53/risk/results/source-artifacts.json",
        "v53/cadence/clocks.py", "v53/tempo/curve.cpp", "v53/balance/trace.cpp",
        "v53/fingering/hands.cpp", "v53/fingering/sequence.cpp",
        "v53/fingering/training.py", "v53/fingering/search.py", "v53/fingering/select_s.py",
        "v53/fingering/fit_s.py", "v53/fingering/players_fit.py",
        "v53/tempo/fit_gauge.py", "v53/balance/fit_r.py", "v53/research/cohort.py",
        "v53/deeprecovery/movement_inputs.py", "v53/risk/results/audit-6238.tsv.gz",
        "v53/fingering/results/layout_summary.tsv.gz", "v53/fingering/results/charts-v53s.tsv.gz",
    ]
    paths += [str(p.relative_to(REPO)) for p in sorted(HERE.glob("*.py"))]
    paths += [str(p.relative_to(REPO)) for p in sorted(HERE.glob("*.cpp"))]
    data = {
        "checkpoint_sha256": sha(checkpoint),
        "input_sha256": state["identity"]["inputs"],
        "calculation_header_sha256": state["identity"]["headers"],
        "completed_stage_sha256": state["completed"],
        "repository_source_sha256": {p: sha(REPO / p) for p in paths},
        "compiler": state["identity"]["compiler"], "python": state["identity"]["python"],
    }
    (HERE / "source-sha256.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    print("Published hashes for", len(data["calculation_header_sha256"]), "calculation files and", len(paths), "repository inputs")


if __name__ == "__main__":
    main()
