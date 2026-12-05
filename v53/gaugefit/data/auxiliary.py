"""Re-estimate player-derived auxiliary targets within T1 training families.

Only restored development anchors contribute. The original outside labels are
masked immediately after loading. This prepares targets; it does not fit a
gauge candidate or evaluate a held-out result.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "v53/deeprecovery"))
from movement_inputs import ensure_aux, save_npz


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    prepared, destination = args.prepared.resolve(), args.destination.resolve()
    if REPO == destination or REPO in destination.parents:
        raise ValueError("Private auxiliary labels must stay outside the public repository")
    os.umask(0o077)
    os.chdir(prepared)
    with np.load("s_inputs.npz", allow_pickle=False) as archive:
        d = {k: archive[k] for k in archive.files}
    d["Y"][~d["dev"]] = np.nan
    assert not np.isfinite(d["Y"][~d["dev"]]).any()
    g = np.array([int(hashlib.sha256(("T1/" + f).encode()).hexdigest()[:8], 16) % 5 for f in d["family"]])
    cache = prepared / "auxiliary-T1"
    cache.mkdir(exist_ok=True)
    destination.mkdir(parents=True, exist_ok=True)
    identity = {"s_inputs_sha256": sha(prepared / "s_inputs.npz"),
                "observations_sha256": sha(prepared / "observations.zip"),
                "entries_sha256": sha(prepared / "entries.json"),
                "helper_sha256": sha(REPO / "v53/deeprecovery/movement_inputs.py"),
                "player_estimation_sha256": sha(REPO / "v53/fingering/players_fit.py"),
                "family_assignment": "int(sha256(('T1/' + family).encode()).hexdigest()[:8], 16) % 5"}
    identity_path = cache / "identity.json"
    if identity_path.exists():
        assert json.loads(identity_path.read_text()) == identity
    else:
        identity_path.write_text(json.dumps(identity, indent=2, sort_keys=True) + "\n")
    mask = d["dev"]
    save_npz(destination / "fold_T1.npz", md=d["md"][mask], family=d["family"][mask], fold_T1=g[mask], timed_index=np.flatnonzero(mask))
    result = {"identity": identity, "folds": {}, "targets_read_for_evaluation": False,
              "outside_targets_masked": True, "gauge_candidates_fitted": 0}
    for fold in range(5):
        train = mask & (g != fold)
        test = mask & (g == fold)
        assert not set(d["family"][train]) & set(d["family"][test])
        path = ensure_aux(d, g, 1, fold, cache)
        with np.load(path, allow_pickle=False) as archive:
            aux = {k: archive[k] for k in archive.files}
        for j, name in enumerate(("easy", "hard")):
            assert not np.isfinite(aux[name][~train, 0]).any()
            assert not np.isfinite(aux[name][np.isfinite(d["Y"][:, j]), 0]).any()
        target = destination / f"aux_T1_{fold}.npz"
        save_npz(target, md=d["md"][mask], fold_T1=g[mask], **{k: v[mask] for k, v in aux.items()})
        result["folds"][str(fold)] = {
            "training_charts": int(train.sum()), "test_charts": int(test.sum()),
            "training_families": len(set(d["family"][train])), "test_families": len(set(d["family"][test])),
            "public_training_anchors": np.isfinite(d["Y"][train]).sum(0).tolist(),
            "auxiliary_targets": {k: int(np.isfinite(v[:, 0]).sum()) for k, v in aux.items()},
            "output_sha256": sha(target),
        }
        (HERE / "auxiliary-T1.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        print("completed", fold, result["folds"][str(fold)], flush=True)
    result["fold_assignment_sha256"] = sha(destination / "fold_T1.npz")
    (HERE / "auxiliary-T1.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
