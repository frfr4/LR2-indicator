"""Small positive within-layout interactions and a marginal-preserving control.

Only md and hand are loaded from the private prepared archive. No targets,
splits, previous predictions, player records or outside evaluation are read.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
MOMENTS = {"easy": (1, 5, 4), "hard": (1, 0, 2)}
MOMENT_NAMES = ("mean", "fourth", "eighth", "peak", "ending", "suffix")
FUNCTIONS = ("return_grip", "wheel_fingers", "endurance_fingers_wheel")
DEVICES = ("keyboard", "controller")
POOLS = ("mean", "rms")


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_hand(hand):
    a = np.asarray(hand, dtype=np.float64)
    if a.ndim != 5 or a.shape[1:] != (6, 2, 6, 10):
        raise ValueError("Expected hand[N,6,2,6,10]")
    if not np.isfinite(a).all() or (a < 0).any():
        raise ValueError("Hand burdens must be finite and nonnegative")
    return a


def groups(hand):
    """Four unnormalized positive physical groups, retaining all six layouts."""
    a = check_hand(hand)
    grip = np.hypot.reduce(a[..., 2:6], axis=-1)
    return a[..., 1], grip, a[..., 7], a[..., 9]


def raw_joint(hand):
    """Return [N,2 devices,6 moments,3 functions,2 pooling statistics]."""
    r, g, w, e = groups(hand)
    local = np.stack((np.sqrt(r) * np.sqrt(g),
                      np.sqrt(w) * np.sqrt(r + g),
                      np.sqrt(e) * np.sqrt(r + g + w)), axis=-1)
    mean = local.mean(axis=1)
    rms = np.hypot.reduce(local, axis=1) / np.sqrt(6.)
    return np.stack((mean, rms), axis=-1)


def raw_independent_marginals(hand):
    """Exact permutation-mixture moments, with no random permutation choice.

    For one position, independently permuted groups are uniform independent
    draws from the same six marginal values. Full permutation averaging thus
    reduces to 6x6 or 6x6x6 sums; the fourth independent factor separates.
    """
    r, g, w, e = [np.moveaxis(a, 1, -1) for a in groups(hand)]
    mr, mg, mw, me = [a.mean(axis=-1) for a in (r, g, w, e)]
    sr, sg, sw, se = [np.sqrt(a).mean(axis=-1) for a in (r, g, w, e)]
    rg = r[..., :, None] + g[..., None, :]
    rgw = rg[..., :, :, None] + w[..., None, None, :]
    mean = np.stack((sr * sg,
                     sw * np.sqrt(rg).mean(axis=(-2, -1)),
                     se * np.sqrt(rgw).mean(axis=(-3, -2, -1))), axis=-1)
    rms = np.stack((np.sqrt(mr) * np.sqrt(mg),
                    np.sqrt(mw) * np.sqrt(mr + mg),
                    np.sqrt(me) * np.sqrt(mr + mg + mw)), axis=-1)
    return np.stack((mean, rms), axis=-1)


def columns(gauge):
    return [f"{device}.{MOMENT_NAMES[moment]}.{function}.{pool}"
            for device in DEVICES for moment in MOMENTS[gauge]
            for function in FUNCTIONS for pool in POOLS]


def encode(hand, *, independent=False, batch_size=128):
    a = check_hand(hand)
    result = {gauge: [] for gauge in MOMENTS}
    operation = raw_independent_marginals if independent else raw_joint
    for start in range(0, len(a), batch_size):
        raw = operation(a[start:start + batch_size])
        if not np.isfinite(raw).all() or (raw < 0).any():
            raise ValueError("Invalid raw joint burden")
        for gauge, moments in MOMENTS.items():
            value = np.log1p(raw[:, :, moments, :, :]).reshape(len(raw), -1)
            assert value.shape[1] == 36
            result[gauge].append(value)
    return {key: np.concatenate(value) for key, value in result.items()}


def permute_groups(hand, permutations):
    """One explicit marginal-preserving counterfactual, for structural checks."""
    a = check_hand(hand)
    result = a.copy()
    for cols, perm in zip(((1,), (2, 3, 4, 5), (7,), (9,)), permutations):
        if sorted(perm) != list(range(6)):
            raise ValueError("Each group permutation must contain the six layout indices")
        for col in cols:
            result[..., col] = np.take(a[..., col], perm, axis=1)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared_archive", type=Path)
    parser.add_argument("private_output", type=Path)
    args = parser.parse_args()
    output = args.private_output.resolve()
    if output == REPO or REPO in output.parents:
        raise ValueError("Row-level features must stay outside the public repository")
    os.umask(0o077)
    output.mkdir(parents=True, exist_ok=True)
    with np.load(args.prepared_archive, allow_pickle=False) as archive:
        md = archive["md"]
        hand = archive["hand"]
    assert len(md) == len(hand) and len(set(md)) == len(md)
    actual = encode(hand)
    marginal = encode(hand, independent=True)
    products = {}
    for name, values in (("joint", actual), ("independent_marginals", marginal)):
        target = output / (name + ".npz")
        temp = target.with_suffix(".part")
        with temp.open("wb") as stream:
            np.savez_compressed(stream, md=md, easy=values["easy"], hard=values["hard"])
        temp.replace(target)
        products[target.name] = sha(target)
    public = {
        "status": "comparison inputs prepared; zero candidate fits and zero accuracy evaluations",
        "charts": len(md), "columns_per_gauge": 36, "loaded_arrays": ["md", "hand"],
        "source_archive_sha256": sha(args.prepared_archive),
        "source_code_sha256": sha(Path(__file__)),
        "specification_sha256": sha(HERE / "specification.json"),
        "products_sha256": products,
        "columns": {gauge: columns(gauge) for gauge in MOMENTS},
        "pair_difference": {
            gauge: {"charts_with_difference_gt_1e_12": int((np.max(np.abs(actual[gauge] - marginal[gauge]), axis=1) > 1e-12).sum()),
                    "maximum_absolute_coordinate_difference": float(np.max(np.abs(actual[gauge] - marginal[gauge])))}
            for gauge in MOMENTS},
    }
    (HERE / "prepared.json").write_text(json.dumps(public, indent=2, sort_keys=True) + "\n")
    print(json.dumps({key: value for key, value in public.items() if key != "columns"}, indent=2))


if __name__ == "__main__":
    main()
