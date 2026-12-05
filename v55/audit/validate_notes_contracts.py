"""Exercise the actual NOTES contracts using synthetic rows only.

No charts, observations, targets, model files, or private prediction bundles are
opened. The preserved training source is hashed, not rerun.
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
NOTES = HERE.parent / "notes"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    sys.path.insert(0, str(NOTES))
    import contracts
    spec = importlib.util.spec_from_file_location("audit_notes_train", NOTES / "train.py")
    training = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(training)

    lock = json.loads((NOTES / "training-lock.json").read_text())
    assert digest(NOTES / "train_executed.py") == lock["train_code_sha256"]
    assert digest(NOTES / "protocol.json") == lock["protocol_sha256"]

    by_fold = {}
    for i in range(1000):
        family = f"synthetic-family-{i}"
        fold = int(hashlib.sha256(("v55/notes/family/" + family).encode()).hexdigest()[:8], 16) % 5
        by_fold.setdefault(fold, family)
        if len(by_fold) == 5:
            break
    families = np.array([by_fold[k] for k in range(5) for _ in range(2)])
    folds = np.repeat(np.arange(5), 2)
    ids = np.array([f"synthetic-chart-{i}" for i in range(len(families))])
    scores = np.full((len(ids), 8), 2.0)
    primary = np.zeros((len(ids), 6), dtype=bool)
    primary[:, 0] = True
    bundle = dict(ids=ids, direct_raw=scores[:, 0], oof_raw=scores[:, 0],
                  direct_scores=scores, oof_scores=scores)
    contracts.require_prediction_bundle(bundle, ids)
    contracts.require_family_folds(ids, families, folds)
    positive, _ = training.metrics(scores, primary, families)
    assert positive["charts"] == len(ids)

    results = []

    def rejected(name, invoke):
        try:
            invoke()
        except ValueError as error:
            results.append(dict(name=name, rejected=True, exception="ValueError", message=str(error)))
        else:
            raise AssertionError(f"Invalid synthetic input accepted: {name}")

    for name, value in (("NaN", np.nan), ("positive_infinity", np.inf), ("negative_infinity", -np.inf)):
        altered = scores.copy()
        altered[-1, 7] = value  # The non-role column must also be finite.
        rejected("actual_metrics_" + name,
                 lambda altered=altered: training.metrics(altered, primary, families))
    rejected("actual_metrics_missing_row", lambda: training.metrics(scores[:-1], primary, families))
    rejected("negative_score", lambda: contracts.finite_array("negative", [-1.], (1,), nonnegative=True))
    rejected("identity_missing_row", lambda: contracts.require_ids("ids", ids[:-1], ids))
    rejected("identity_reordered", lambda: contracts.require_ids("ids", ids[::-1], ids))
    duplicate = ids.copy()
    duplicate[-1] = duplicate[0]
    rejected("identity_duplicate", lambda: contracts.require_ids("ids", duplicate, ids))
    rejected("empty_primary", lambda: contracts.require_primary(np.zeros_like(primary), len(ids)))
    rejected("no_comparison_role", lambda: contracts.require_primary(np.ones_like(primary), len(ids)))
    crossing = folds.copy()
    crossing[1] = 1
    rejected("family_crossing_folds", lambda: contracts.require_family_folds(ids, families, crossing))
    fractional = folds.astype(float)
    fractional[0] = .5
    rejected("noninteger_fold", lambda: contracts.require_family_folds(ids, families, fractional))
    for key, value in (("direct_raw", np.nan), ("oof_raw", np.inf), ("direct_scores", np.inf), ("oof_scores", np.nan)):
        altered = copy.deepcopy(bundle)
        altered[key].flat[-1] = value
        rejected("prediction_bundle_" + key, lambda altered=altered: contracts.require_prediction_bundle(altered, ids))
    catalogue = dict(ids=ids, notes_raw=np.full(len(ids), 2.), scores=scores.copy())
    contracts.require_prediction_bundle(catalogue, ids, catalogue=True)
    catalogue["scores"][-1, 0] = np.nan
    rejected("catalogue_nonfinite", lambda: contracts.require_prediction_bundle(catalogue, ids, catalogue=True))

    report = dict(
        schema="v55-notes-synthetic-contract-audit-1", passed=True,
        source_sha256={str(path.relative_to(HERE.parents[1])): digest(path) for path in
                       (NOTES / "contracts.py", NOTES / "train.py", NOTES / "train_executed.py", NOTES / "protocol.json")},
        preserved_executed_source_matches_training_lock=True,
        positive_control=dict(charts=len(ids), families=5, prediction_bundle=True, family_folds=True,
                              actual_metric_charts=positive["charts"]),
        rejected_cases=len(results), cases=results,
        private_targets_read=False, actual_predictions_read=False, new_fits=0,
        scope="Post-fit robustness checks on synthetic inputs; they do not retroactively alter the 72 executed solves or prove human accuracy.")
    (HERE / "notes-contract.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(dict(passed=True, rejected_cases=len(results), new_fits=0)))


if __name__ == "__main__":
    main()
