"""Create a separately sealed development set from confirmed source families.

Only historical development targets are loaded. Original outside targets remain
in the untouched sealed-outside.npz. Removed development rows are quarantined,
not appended to the historical outside accuracy denominator.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parents[2]


def sha(path):
    with Path(path).open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True)+"\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("historical_dataset", type=Path)
    p.add_argument("historical_prepared", type=Path)
    p.add_argument("confirmed", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("prepared", type=Path)
    p.add_argument("--public", type=Path)
    a = p.parse_args()
    destination, prepared = a.destination.resolve(), a.prepared.resolve()
    if any(path.is_relative_to(REPO) for path in (destination, prepared)):
        raise ValueError("Row-level data must remain private")
    os.umask(0o077)
    destination.mkdir(parents=True, exist_ok=True)
    prepared.mkdir(parents=True, exist_ok=True)
    confirmed = json.loads(a.confirmed.read_bytes())
    if confirmed["missing"]:
        raise ValueError("All nominated original sources must be present before correction")
    cross = {r["md5"]: r for r in confirmed["crosswalk"]}
    original_path = a.historical_dataset / "development.npz"
    with np.load(original_path, allow_pickle=False) as z:
        old = {k: z[k] for k in z.files}
    assert old["dev"].all() and len(old["md"]) == 2027
    keep = np.array([cross[str(k)]["development"] for k in old["md"]])
    schema = json.loads((a.historical_dataset / "schema.json").read_bytes())
    rows = set(schema["row_arrays"])
    axes = set(schema["gauge_row_arrays"])
    d = {k: v[keep] if k in rows else v[:, keep] if k in axes else v for k, v in old.items()}
    d["family"] = np.array([cross[str(k)]["family"] for k in d["md"]])
    d["fold"] = np.array([int(hashlib.sha256(f.encode()).hexdigest()[:8], 16) % 5 for f in d["family"]])
    d["old_family"] = old["family"][keep]
    d["old_fold"] = old["fold"][keep]
    np.savez_compressed(destination / "development.npz", **d)
    dropped = {k: v[~keep] if k in rows else v[:, ~keep] if k in axes else v for k, v in old.items()}
    np.savez_compressed(destination / "quarantined-development.npz", **dropped)
    # Rebuild auxiliary inputs without even materializing the old outside Y.
    with np.load(a.historical_prepared / "s_inputs.npz", allow_pickle=False) as z:
        full = {k: z[k] for k in z.files if k != "Y"}
    full["family"] = np.array([cross[str(k)]["family"] for k in full["md"]])
    full["dev"] = np.array([cross[str(k)]["development"] for k in full["md"]])
    full["fold"] = np.array([int(hashlib.sha256(f.encode()).hexdigest()[:8], 16) % 5 for f in full["family"]])
    full["Y"] = np.full((len(full["md"]), 2), np.nan)
    pos = {str(k): i for i, k in enumerate(full["md"])}
    for k, y in zip(d["md"], d["Y"], strict=True):
        full["Y"][pos[str(k)]] = y
    assert not np.isfinite(full["Y"][~full["dev"]]).any()
    assert not set(full["family"][full["dev"]]) & set(full["family"][~full["dev"]])
    assert set(d["md"]) == set(full["md"][full["dev"]])
    np.savez(prepared / "s_inputs.npz", **full)
    for name in ("entries.json", "mapping.json", "observations.zip"):
        path = prepared / name
        if not path.exists():
            path.symlink_to((a.historical_prepared / name).resolve())
    report = {"schema": "v54-gauge-corrected-development-1",
              "historical_development_charts": len(old["md"]),
              "development_charts": len(d["md"]), "development_families": len(set(d["family"])),
              "reference_targets": np.isfinite(d["Y"]).sum(0).tolist(),
              "quarantined_development_charts": int((~keep).sum()),
              "historical_outside_charts": 808,
              "outside_targets_opened": False, "outside_denominator_expanded": False,
              "new_fits": 0,
              "family_rule": "Merge only source-confirmed historical components; any protected historical family stays excluded from fitting",
              "fold_rule": "SHA256(family) and SHA256(T1/family), first eight hexadecimal digits modulo five",
              "historical_data_sha256": sha(original_path), "confirmed_crosswalk_sha256": sha(a.confirmed),
              "development_sha256": sha(destination / "development.npz"),
              "prepared_sha256": sha(prepared / "s_inputs.npz"),
              "code_sha256": sha(Path(__file__)),
              "source_specifications_unchanged": ["physical input coordinates", "target values retained in development", "S/R loss", "gauge costs", "model hyperparameters", "selection gates"]}
    dump(destination / "manifest.json", report)
    if a.public:
        a.public.parent.mkdir(parents=True, exist_ok=True)
        dump(a.public, report)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
