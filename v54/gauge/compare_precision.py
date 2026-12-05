"""Compare the two fixed physical feature resolutions without reading labels."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("p32", type=Path)
    p.add_argument("p64", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    with np.load(a.p32 / "independent-stable.npz", allow_pickle=False) as x, np.load(
            a.p64 / "independent-stable.npz", allow_pickle=False) as y:
        assert np.array_equal(x["md"], y["md"])
        count = len(x["md"])
        rows = {}
        for label in ("easy", "hard"):
            assert x[label].shape == y[label].shape == (count, 4)
            assert np.isfinite(x[label]).all() and np.isfinite(y[label]).all()
            diff = np.abs(y[label] - x[label])
            physical_x, physical_y = np.expm1(x[label]), np.expm1(y[label])
            relative = np.abs(physical_y - physical_x) / np.maximum(np.abs(physical_x), 1e-12)
            rows[label] = {"log1p_absolute_mean": diff.mean(0).tolist(),
                           "log1p_absolute_p95": np.quantile(diff, .95, axis=0).tolist(),
                           "log1p_absolute_max": diff.max(0).tolist(),
                           "physical_relative_mean": relative.mean(0).tolist(),
                           "physical_relative_p95": np.quantile(relative, .95, axis=0).tolist(),
                           "physical_relative_max": relative.max(0).tolist()}
    reports = [json.loads((path / "report.json").read_bytes()) for path in (a.p32, a.p64)]
    assert [r["paths"] for r in reports] == [32, 64]
    assert all(r["ratio"] == 1.025 and r["mode_mask"] == 1 for r in reports)
    assert reports[0]["clock_sha256"] == reports[1]["clock_sha256"]
    result = {"schema": "v54-gauge-precision-convergence-1", "charts": count,
              "coordinates_per_lamp": ["keyboard_mean", "keyboard_fourth", "controller_mean", "controller_fourth"],
              "resolutions": [32, 64], "ratio": 1.025, "difference_64_minus_32": rows,
              "features_sha256": {"32": sha(a.p32 / "independent-stable.npz"),
                                   "64": sha(a.p64 / "independent-stable.npz")},
              "new_fits": 0, "targets_loaded": False,
              "interpretation": "A numerical sensitivity report, not accuracy or an automatic convergence certificate; resolution selection remains fixed at 64"}
    a.output.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    print(json.dumps({"charts": count, "new_fits": 0, "targets_loaded": False}))


if __name__ == "__main__":
    main()
