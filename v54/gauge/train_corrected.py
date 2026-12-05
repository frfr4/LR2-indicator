"""Run the unchanged gauge fitter on the audited corrected development cohort.

This adapter changes the cohort shape guard and includes its own provenance.
The fitting, regularization, prediction, auxiliary checks and metrics remain the
v53/gaugefit implementation. The numeric adoption gates are unchanged.
"""
from pathlib import Path
import json
import sys

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "v53/gaugefit"))
import train
import numpy as np


def load_development(path):
    path = Path(path)
    if path.name != "development.npz":
        raise ValueError("Only isolated corrected development input is permitted")
    manifest = json.loads((path.parent / "manifest.json").read_bytes())
    if manifest["schema"] != "v54-gauge-corrected-development-1":
        raise ValueError("Missing corrected-cohort provenance")
    assert train.sha(path) == manifest["development_sha256"]
    with np.load(path, allow_pickle=False) as a:
        d = {k: a[k] for k in a.files}
    n = manifest["development_charts"]
    assert len(d["md"]) == n and d["dev"].all()
    assert len(set(d["family"])) == manifest["development_families"]
    assert np.array_equal(np.isfinite(d["Y"]).sum(0), manifest["reference_targets"])
    assert d["X"].shape == (2, n, 163)
    assert len(set(d["md"])) == n
    return d


if __name__ == "__main__":
    train.load_development = load_development
    original_sources = train.sources
    train.sources = lambda: [*original_sources(), Path(__file__), Path(__file__).with_name("corrected_inputs.py"),
                             Path(__file__).with_name("confirm_families.py"),
                             Path(__file__).with_name("corrected-protocol.json")]
    train.main()
