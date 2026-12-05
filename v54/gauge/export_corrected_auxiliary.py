"""Validate and expose only corrected-development auxiliary targets to training."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parents[2]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prepared", type=Path)
    p.add_argument("dataset", type=Path)
    p.add_argument("--public", type=Path)
    a = p.parse_args()
    if any(p.resolve().is_relative_to(REPO) for p in (a.prepared, a.dataset)):
        raise ValueError("Individual auxiliary records must remain private")
    manifest = json.loads((a.dataset / "manifest.json").read_bytes())
    assert sha(a.prepared / "s_inputs.npz") == manifest["prepared_sha256"]
    with np.load(a.prepared / "s_inputs.npz", allow_pickle=False) as z:
        md, dev, family, original, target = (z[k] for k in ("md", "dev", "family", "fold", "Y"))
    with np.load(a.dataset / "development.npz", allow_pickle=False) as z:
        assert np.array_equal(z["md"], md[dev])
    reports = []
    for split in (0, 1):
        group = original if split == 0 else np.array([
            int(hashlib.sha256(("T1/"+f).encode()).hexdigest()[:8], 16) % 5 for f in family])
        for fold in range(5):
            train = dev & (group != fold)
            assert not set(family[train]) & set(family[~train])
            name = f"aux_{fold}.npz" if split == 0 else f"aux_T1_{fold}.npz"
            if split == 0:
                with np.load(a.prepared / f"s_aux_{fold}.npz", allow_pickle=False) as z:
                    whole = {k: z[k] for k in z.files}
                for j, gauge in enumerate(("easy", "hard")):
                    assert not np.isfinite(whole[gauge][~train, 0]).any()
                    assert not np.isfinite(whole[gauge][np.isfinite(target[:, j]), 0]).any()
                np.savez_compressed(a.dataset / name, md=md[dev], fold=group[dev],
                                    **{k: v[dev] for k, v in whole.items()})
            with np.load(a.dataset / name, allow_pickle=False) as z:
                assert np.array_equal(z["md"], md[dev])
                count = {}
                for j, gauge in enumerate(("easy", "hard")):
                    x = z[gauge]
                    assert not np.isfinite(x[group[dev] == fold, 0]).any()
                    assert not np.isfinite(x[np.isfinite(target[dev, j]), 0]).any()
                    count[gauge] = int(np.isfinite(x[:, 0]).sum())
            reports.append({"split": split, "fold": fold, "training_charts": int(train.sum()),
                            "training_families": len(set(family[train])),
                            "auxiliary_targets": count, "sha256": sha(a.dataset / name)})
    result = {"schema": "v54-gauge-corrected-auxiliary-check-1", "cohort_sha256": manifest["development_sha256"],
              "folds": reports, "outside_targets_opened": False,
              "auxiliary_fold_sets": 10, "gauge_candidate_fits": 0,
              "checks": "All borrowed targets are missing in validation or protected families and on public reference rows"}
    (a.dataset / "auxiliary-check.json").write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    if a.public:
        a.public.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    print(json.dumps({"auxiliary_fold_sets": 10, "all_family_separation_checks": True}))


if __name__ == "__main__":
    main()
