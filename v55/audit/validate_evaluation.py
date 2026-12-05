"""Exercise the real gauge evaluator with wholly synthetic inputs only."""
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    code_path = REPO / "v55/gauge/evaluation.py"
    protocol_path = REPO / "v55/gauge/protocol.json"
    protocol_bytes = protocol_path.read_bytes()
    protocol = json.loads(protocol_bytes)
    code_sha = sha(code_path.read_bytes())
    assert protocol["source_sha256"]["evaluation.py"] == code_sha
    spec = importlib.util.spec_from_file_location("v55_audit_gauge_evaluation", code_path)
    evaluation = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(evaluation)

    # The last chart has no references. Its prediction must still be finite:
    # an unlabeled row is not permission to conceal a computation failure.
    truth = np.array([[2., 3.], [14., 15.], [26., 27.],
                      [np.nan, 28.], [24., 25.], [np.nan, np.nan]])
    baseline = np.array([[2.1, 3.2], [14.3, 15.1], [26.1, 27.1],
                         [27., 28.], [24.2, 25.1], [5., 7.]])
    identities = np.array([f"synthetic-chart-{i}" for i in range(len(truth))])
    families = np.array([f"synthetic-family-{i // 2}" for i in range(len(truth))])
    fixed_masks = evaluation.masks(truth, baseline)
    measured = evaluation.measure(baseline, identities, truth, identities, families, fixed_masks)
    assert evaluation.gate(measured, measured)["passed"]
    counts = {name: measured[name]["all"]["n"] for name in evaluation.GAUGES}
    assert counts == {"easy": 4, "hard": 5, "gap": 4}

    invalid = []
    for name, value in (("nan_on_unlabeled_row", np.nan), ("infinity_on_unlabeled_row", np.inf)):
        prediction = baseline.copy()
        prediction[-1, 0] = value
        invalid.append((name, prediction, identities.copy()))
    invalid.append(("missing_row", baseline[:-1].copy(), identities[:-1].copy()))
    order = np.array([1, 0, 2, 3, 4, 5])
    invalid.append(("reordered_rows_and_identities", baseline[order].copy(), identities[order].copy()))
    outcomes = []
    for name, prediction, ids in invalid:
        try:
            evaluation.measure(prediction, ids, truth, identities, families, fixed_masks)
        except ValueError as error:
            outcomes.append({"case": name, "rejected": True, "error": str(error)})
        else:
            raise AssertionError("Invalid prediction was accepted: " + name)

    record = {
        "schema": "v55-audit-evaluation-contract-1",
        "checked_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "entrypoint": "v55/gauge/evaluation.py::measure",
        "evaluation_sha256": code_sha, "protocol_sha256": sha(protocol_bytes),
        "test_source_sha256": sha(Path(__file__).read_bytes()),
        "synthetic_rows": len(truth), "private_targets_opened": False,
        "sealed_outside_opened": False, "candidate_predictions_opened": False,
        "new_fits": 0, "valid_control_accepted": True,
        "valid_control_denominators": counts, "self_comparison_gate_passed": True,
        "invalid_cases": outcomes, "passed": True,
    }
    (HERE / "evaluation-contract.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"valid_control": True, "rejected_invalid_cases": len(outcomes),
                      "evaluation_sha256": code_sha, "protocol_sha256": sha(protocol_bytes)}, indent=2))


if __name__ == "__main__":
    main()
