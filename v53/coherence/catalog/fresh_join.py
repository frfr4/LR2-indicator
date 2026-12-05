"""Join previously executed native S/JACK diagnostics to the archived catalog.

This does not re-run charts and does not treat provisional rows as confirmed.
"""
import argparse
from collections import Counter
import csv
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main(native, private):
    private = private.resolve()
    if private.is_relative_to(REPO):
        raise ValueError("private output belongs outside Git")
    private.mkdir(parents=True, exist_ok=True)
    source = REPO / "v53/fingering/results/charts-v53s.tsv.gz"
    timed_source = REPO / "v53/cadence/results/all.tsv.gz"
    with gzip.open(source, "rt") as f:
        cat = {r[0]: r for r in csv.reader(f, delimiter="\t")}
    with gzip.open(timed_source, "rt") as f:
        timed = {r["md5"] for r in csv.DictReader(f, delimiter="\t")}
    rows = json.loads(native.read_text())
    assert len(rows) == len({r["md5"] for r in rows}) == 1007
    assert len(cat) == 6238 and len(timed) == 2835
    joined = []
    for r in rows:
        key = r["md5"]
        if key not in cat:
            continue
        c = cat[key]
        a = np.rint(100 * np.array(c[1:9], float)).astype(int)
        b = np.rint(100 * np.array(r["s"], float)).astype(int)
        g = np.rint(100 * np.array([c[13], c[12]], float)).astype(int)
        n = np.rint(100 * np.array(r["lamps_s"], float)).astype(int)
        group = ("confirmed_timed" if c[-1] == "timed" else
                 "provisional_with_original_time" if key in timed else "summary_no_archived_time")
        joined.append({"md5": key, "group": group, "radar_native_S_minus_archive_cents": (b-a).tolist(),
                       "lamps_native_S_minus_archive_cents": (n-g).tolist(),
                       "new_JACK_fix_lamp_delta_cents": np.rint(100 *
                           (np.array(r["lamps_candidate"]) - np.array(r["lamps_s"]))).astype(int).tolist(),
                       "raw_JACK_fix_lamp_delta": (np.array(r["gauge_unrounded_candidate"]) -
                                                  np.array(r["gauge_unrounded_s"])).tolist()})

    def summary(records):
        if not records:
            return {"n": 0}
        a = np.array([r["radar_native_S_minus_archive_cents"] for r in records])
        b = np.array([r["lamps_native_S_minus_archive_cents"] for r in records])
        g = np.array([r["new_JACK_fix_lamp_delta_cents"] for r in records])
        h = np.array([r["raw_JACK_fix_lamp_delta"] for r in records])
        return {"n": len(records), "any_radar_different": int((a != 0).any(1).sum()),
                "axis_different": dict(zip(("NOTES", "TECH", "DELAY", "JACK", "CHORD", "STAMINA", "SCRATCH", "SOF-LAN"),
                                            (int(v) for v in (a != 0).sum(0)))),
                "radar_max_abs_points": float(np.abs(a).max()) / 100,
                "any_lamp_different": int((b != 0).any(1).sum()),
                "EASY_different": int((b[:, 0] != 0).sum()),
                "HARD_different": int((b[:, 1] != 0).sum()),
                "EASY_max_abs_points": float(np.abs(b[:, 0]).max()) / 100,
                "HARD_max_abs_points": float(np.abs(b[:, 1]).max()) / 100,
                "new_JACK_fix_lamp_changed": int((g != 0).any(1).sum()),
                "new_JACK_fix_lamp_max_raw_delta": float(np.abs(h).max())}

    output = {"schema": "openlr2.coherence.catalog_native_join.v1", "native_unique_originals": len(rows),
              "radar_comparison": "native_S_before_JACK_fix_vs_archived_S",
              "archive_catalog_rows": len(cat), "exact_key_joined": len(joined),
              "not_in_archive": len(rows)-len(joined),
              "overall": summary(joined),
              "by_archive_state": {s: summary([r for r in joined if r["group"] == s]) for s in
                                   ("confirmed_timed", "provisional_with_original_time", "summary_no_archived_time")},
              "native_input_sha256": sha(native), "catalog_sha256": sha(source),
              "archived_timed_index_sha256": sha(timed_source),
              "new_native_executions": 0, "actual_fits": 0,
              "meaning": "Reaggregation of native original-chart results already run in this session; not independent new validation."}
    (private / "native-archive-join-private.json").write_text(json.dumps(joined, indent=2) + "\n")
    output["private_join_sha256"] = sha(private / "native-archive-join-private.json")
    (HERE / "native-archive-join.json").write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--native", type=Path, required=True)
    p.add_argument("--private", type=Path, required=True)
    args = p.parse_args()
    main(args.native, args.private)
