"""Truth-based fixed denominators and zero-regression development gates."""
from __future__ import annotations

import hashlib
import numpy as np

GAUGES = ("easy", "hard", "gap")
BANDS = (("below1", None, 1), ("1to3", 1, 3), ("3to5", 3, 5),
         ("5to15", 5, 15), ("15to23", 15, 23), ("23to25", 23, 25),
         ("25to26", 25, 26), ("26to28", 26, 28), ("above28", 28, None))


def validate(prediction, md5, truth, expected_md5):
    prediction, truth = np.asarray(prediction), np.asarray(truth)
    md5, expected_md5 = np.asarray(md5), np.asarray(expected_md5)
    if truth.ndim != 2 or truth.shape[1] != 2 or np.isinf(truth).any():
        raise ValueError("Invalid frozen truth shape/value")
    if expected_md5.shape != (len(truth),) or len(set(expected_md5)) != len(truth):
        raise ValueError("Invalid frozen identity list")
    if md5.shape != expected_md5.shape or not np.array_equal(md5, expected_md5):
        raise ValueError("Prediction identities/order differ from the frozen cohort")
    if prediction.shape != truth.shape or not np.isfinite(prediction).all():
        raise ValueError("Every frozen row requires two finite predictions")


def cents(values):
    return np.copysign(np.floor(np.abs(values) * 100 + .5), values)


def errors(prediction, truth):
    value = (cents(prediction) - cents(truth)) / 100
    return np.column_stack((value, value[:, 1] - value[:, 0]))


def masks(truth, baseline_prediction):
    """Build once from frozen truth and the baseline, never from a candidate."""
    reference = np.column_stack((truth, truth[:, 1]))
    valid = np.column_stack((np.isfinite(truth), np.isfinite(truth).all(1)))
    signed = errors(baseline_prediction, truth)
    result = {}
    for j, gauge in enumerate(GAUGES):
        groups = {"all": valid[:, j]}
        for label, low, high in BANDS:
            chosen = valid[:, j].copy()
            if low is not None:
                chosen &= reference[:, j] > low if label == "above28" else reference[:, j] >= low
            if high is not None:
                chosen &= reference[:, j] <= high if label == "26to28" else reference[:, j] < high
            groups[label] = chosen
        for label, chosen in (("baseline_under", signed[:, j] < 0),
                              ("baseline_over", signed[:, j] > 0),
                              ("baseline_exact", signed[:, j] == 0)):
            groups[label] = chosen & valid[:, j]
        result[gauge] = groups
    return result


def denominators(frozen_masks, family):
    return {g: {name: dict(n=int(mask.sum()), families=len(set(family[mask])),
                          mask_sha256=hashlib.sha256(np.asarray(mask, np.uint8).tobytes()).hexdigest())
                for name, mask in groups.items()} for g, groups in frozen_masks.items()}


def measure(prediction, md5, truth, expected_md5, family, frozen_masks):
    validate(prediction, md5, truth, expected_md5)
    err = errors(prediction, truth)
    result = {}
    for j, gauge in enumerate(GAUGES):
        result[gauge] = {}
        for label, mask in frozen_masks[gauge].items():
            if mask.shape != (len(truth),) or not np.isfinite(err[mask, j]).all():
                raise ValueError("A frozen denominator contains an invalid prediction/target")
            n = int(mask.sum())
            row = dict(n=n, families=len(set(family[mask])), verified=bool(n))
            if n:
                value = err[mask, j]; absolute = np.abs(value)
                row.update(mae=float(absolute.mean()), p90=float(np.quantile(absolute, .9)),
                           maximum=float(absolute.max()), bias=float(value.mean()),
                           underestimate_mae=float(np.maximum(-value, 0).mean()),
                           overestimate_mae=float(np.maximum(value, 0).mean()))
                if j < 2:
                    eligible = truth[mask, j] <= 28
                    hit = absolute * 100 < np.where(truth[mask, j] < 25, 30, 20)
                    row.update(strict_eligible=int(eligible.sum()), strict_hits=int((hit & eligible).sum()))
            result[gauge][label] = row
    both = np.isfinite(truth).all(1) & (truth <= 28).all(1)
    cent_error = np.abs(cents(prediction) - cents(truth))
    result["both_strict"] = dict(n=int(both.sum()), hits=int((both & (cent_error < np.where(truth < 25, 30, 20)).all(1)).sum()))
    return result


def gate(candidate, baseline, epsilon=1e-9):
    checks = {}
    for g in GAUGES:
        if set(candidate[g]) != set(baseline[g]):
            raise ValueError("Candidate groups differ from frozen baseline")
        for label, b in baseline[g].items():
            a = candidate[g][label]
            if (a["n"], a["families"], a["verified"]) != (b["n"], b["families"], b["verified"]):
                raise ValueError("Candidate denominator differs from the baseline")
            if not b["verified"]:
                continue  # Explicitly unverified; never counted as a passed metric.
            if label == "baseline_exact":
                continue  # Diagnostic only; these rows remain in all/band gates.
            fields = ("mae",) if label.startswith("baseline_") else ("mae", "p90", "maximum")
            for field in fields:
                checks[f"{g}/{label}/{field}"] = a[field] <= b[field] + epsilon
            if g != "gap":
                if a["strict_eligible"] != b["strict_eligible"]:
                    raise ValueError("Strict-hit eligibility changed")
                checks[f"{g}/{label}/strict_hits"] = a["strict_hits"] >= b["strict_hits"]
    if candidate["both_strict"]["n"] != baseline["both_strict"]["n"]:
        raise ValueError("Paired strict denominator changed")
    checks["both_strict/hits"] = candidate["both_strict"]["hits"] >= baseline["both_strict"]["hits"]
    return dict(passed=all(checks.values()), checks=checks,
                failures=[key for key, passed in checks.items() if not passed])
