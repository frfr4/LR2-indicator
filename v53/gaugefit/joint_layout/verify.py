"""Structural controls for H2; reads hand measurements, never target arrays."""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path
import sys

import numpy as np

from transform import (HERE, REPO, check_hand, encode, groups, permute_groups,
                       raw_independent_marginals, raw_joint, sha)

sys.path.insert(0, str(REPO / "v53/fingering"))
from search import tuning


def maximum(a, b):
    return float(np.max(np.abs(np.asarray(a) - np.asarray(b))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared_archive", type=Path)
    args = parser.parse_args()
    with np.load(args.prepared_archive, allow_pickle=False) as archive:
        hand = check_hand(archive["hand"])
    reorder = [5, 2, 4, 0, 3, 1]
    permutations = [[0, 1, 2, 3, 4, 5], [3, 4, 5, 0, 1, 2],
                    [1, 2, 3, 4, 5, 0], [4, 5, 0, 1, 2, 3]]
    counterfactual = permute_groups(hand, permutations)
    assert maximum(np.sort(hand, axis=1), np.sort(counterfactual, axis=1)) == 0.
    old_summary = [maximum(tuning({"hand": hand}, j, "physical"),
                           tuning({"hand": counterfactual}, j, "physical")) for j in (0, 1)]
    assert max(old_summary) < 1e-12
    base = encode(hand)
    shuffled = encode(hand, independent=True)
    relabeled = encode(hand[:, reorder])
    relabeled_shuffled = encode(hand[:, reorder], independent=True)
    marginal_counterfactual = encode(counterfactual, independent=True)
    original_counterfactual = encode(counterfactual)
    device_swap = encode(hand[:, :, ::-1])
    metrics = {
        "charts": len(hand), "read_arrays": ["hand"],
        "source_archive_sha256": sha(args.prepared_archive), "transform_sha256": sha(HERE / "transform.py"),
        "raw_channel_marginals_max_abs_delta": 0., "old_S_hand_42_coordinate_max_abs_delta": old_summary,
        "layout_order_invariance": {}, "device_equivariance": {}, "ablation_invariance": {},
        "actual_changes_under_independent_group_permutation": {},
    }
    for gauge in ("easy", "hard"):
        order_error = max(maximum(base[gauge], relabeled[gauge]), maximum(shuffled[gauge], relabeled_shuffled[gauge]))
        device_error = maximum(base[gauge].reshape(-1, 2, 18)[:, ::-1], device_swap[gauge].reshape(-1, 2, 18))
        marginal_error = maximum(shuffled[gauge], marginal_counterfactual[gauge])
        assert max(order_error, device_error, marginal_error) < 1e-12
        metrics["layout_order_invariance"][gauge] = order_error
        metrics["device_equivariance"][gauge] = device_error
        metrics["ablation_invariance"][gauge] = marginal_error
        metrics["actual_changes_under_independent_group_permutation"][gauge] = int((np.max(np.abs(base[gauge] - original_counterfactual[gauge]), axis=1) > 1e-12).sum())
    # All quantities in these controls are synthetic physical inputs. No
    # empirical extrema or learned cutoffs are used in the representation.
    rng = np.random.default_rng(5301205)
    sample = np.exp(rng.normal(size=(8, 6, 2, 6, 10)))
    metrics["uniform_scale_homogeneity_relative_error"] = {}
    for name, operation in (("joint", raw_joint), ("independent_marginals", raw_independent_marginals)):
        value = operation(sample)
        worst = 0.
        for scale in (0., .25, 2., 16., 1024., 1e6):
            expected = value * scale
            error = maximum(operation(sample * scale), expected) / max(1., float(expected.max()))
            worst = max(worst, error)
        assert worst < 1e-12
        enlarged = operation(sample + np.abs(rng.normal(size=sample.shape)))
        assert (enlarged >= value - 1e-12).all()
        assert np.isfinite(operation(sample * 1e6)).all()
        metrics["uniform_scale_homogeneity_relative_error"][name] = worst
    metrics["nonnegative_raw_monotonic_component_increase"] = True
    metrics["scales_tested"] = [0., .25, 2., 16., 1024., 1e6]
    # Independently enumerate the 6^4 group-position combinations for one
    # device/moment, without using the analytic factorization in transform.py.
    r, g, w, e = [a[0, :, 0, 0] for a in groups(sample[:1])]
    local = np.array([[np.sqrt(r[i] * g[j]), np.sqrt(w[k] * (r[i] + g[j])),
                       np.sqrt(e[l] * (r[i] + g[j] + w[k]))]
                      for i, j, k, l in itertools.product(range(6), repeat=4)])
    enumerated = np.stack((local.mean(0), np.sqrt((local * local).mean(0))), axis=-1)
    analytic = raw_independent_marginals(sample[:1])[0, 0, 0]
    enum_error = maximum(enumerated, analytic)
    assert enum_error < 1e-12
    metrics["independent_6_to_four_combinations"] = len(local)
    metrics["analytic_vs_enumerated_pool_max_abs_delta"] = enum_error
    aligned = np.zeros((1, 6, 2, 6, 10))
    burden = np.array([9., 1., 0., 0., 0., 0.])[None, :, None, None]
    aligned[..., 1] = burden
    aligned[..., 2] = burden
    separated = permute_groups(aligned, permutations)
    assert maximum(np.sort(aligned, axis=1), np.sort(separated, axis=1)) == 0.
    assert maximum(raw_independent_marginals(aligned), raw_independent_marginals(separated)) == 0.
    a = raw_joint(aligned)[0, 0, 1, 0, 0]
    b = raw_joint(separated)[0, 0, 1, 0, 0]
    assert a > b
    metrics["same_marginals_different_layout_association"] = {"aligned_return_grip_mean": float(a),
        "separated_return_grip_mean": float(b), "ablation_max_abs_delta": 0.}
    metrics["candidate_fits"] = 0
    metrics["accuracy_evaluations"] = 0
    (HERE / "controls.json").write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
