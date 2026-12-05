"""Read-only descriptive audit of archived S radar and lamp values.

No new fit, score transformation, chart-specific exception or product output.
Per-chart joins and public reference targets stay outside the Git repository.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from scipy.stats import spearmanr

REPO = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO / "v53/research"))
from cohort import Cohort, AXES, PRIMARY

SOURCES = {
    "S_catalog": "v53/fingering/results/charts-v53s.tsv.gz",
    "lamp_metadata": "v53/balance/results/lamps.tsv.gz",
    "timed_radar": "v53/balance/results/axes.tsv.gz",
    "timed_metadata": "v53/cadence/results/all.tsv.gz",
    "gauge_inputs": "v53/risk/results/chart-inputs.tsv.gz",
    "motion_summary": "v53/recovery/data/audit/all_6238.csv.gz",
    "family_builder": "v53/research/cohort.py",
    "family_source_manifest": "v53/recovery/data/SHA256SUMS.txt",
    "legacy_title_aliases": "OpenLR2_SelectRadar_Addon.zip",
}
BANDS = [("below1", -np.inf, 1), ("1_to_below3", 1, 3),
         ("3_to_below5", 3, 5), ("5_to_below10", 5, 10),
         ("10_to_below15", 10, 15), ("15_to_below20", 15, 20),
         ("20_to_below23", 20, 23), ("23_to_below24", 23, 24),
         ("24_to_below25", 24, 25), ("25_to_below26", 25, 26),
         ("26_to_below28", 26, 28), ("28_plus", 28, np.inf)]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def read(name, header=True, delimiter="\t"):
    p = REPO / name
    with gzip.open(p, "rt", encoding="utf-8-sig", newline="") as f:
        return list((csv.DictReader if header else csv.reader)(f, delimiter=delimiter))


def number(value):
    return float(value) if value not in ("", "NA", None) else np.nan


def scalar(x):
    return round(float(x), 9) if np.isfinite(x) else None


def stats(x):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    if not len(x):
        return {"n": 0}
    q = np.quantile(x, [.1, .5, .9, .95])
    return dict(n=len(x), mean=scalar(x.mean()), min=scalar(x.min()),
                q10=scalar(q[0]), median=scalar(q[1]), q90=scalar(q[2]),
                p95=scalar(q[3]), max=scalar(x.max()))


def correlation(a, b):
    use = np.isfinite(a) & np.isfinite(b)
    n = int(use.sum())
    if n < 3 or np.ptp(a[use]) == 0 or np.ptp(b[use]) == 0:
        return dict(n=n, rho=None)
    return dict(n=n, rho=scalar(spearmanr(a[use], b[use]).statistic))


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2,
                                   sort_keys=True, allow_nan=False) + "\n")


def run(private, tables):
    private = private.resolve()
    if private.is_relative_to(REPO):
        raise ValueError("Per-chart data must be outside the repository")
    private.mkdir(parents=True, exist_ok=True)
    source_hashes = {k: dict(file=p, sha256=sha(REPO / p)) for k, p in SOURCES.items()}
    catalog = read(SOURCES["S_catalog"], False)
    keys = [r[0] for r in catalog]
    assert len(keys) == len(set(keys)) == 6238
    assert all(len(r) == 15 for r in catalog)
    radar = np.array([r[1:9] for r in catalog], float)
    late = np.array([int(r[9]) for r in catalog])
    shortfall = np.array([float(r[10]) for r in catalog])
    lamp = np.array([[r[13], r[12]] for r in catalog], float)
    source = np.array([r[14] for r in catalog])
    assert np.isfinite(radar).all() and (radar >= 0).all() and np.isfinite(lamp).all()
    metadata = {r["md5"]: r for r in read(SOURCES["lamp_metadata"])}
    gauge = {r["md5"]: r for r in read(SOURCES["gauge_inputs"])}
    motions = {r["md5"]: r for r in read(SOURCES["motion_summary"], delimiter=",")}
    timed_metadata = {r["md5"]: r for r in read(SOURCES["timed_metadata"])}
    known_radar = {r["md5"]: r for r in read(SOURCES["timed_radar"])}
    assert set(keys) == set(metadata) == set(gauge) == set(motions)
    assert set(timed_metadata) == set(known_radar)
    timed = np.array([r["onsets"] == "1" for k in keys for r in [metadata[k]]])
    assert timed.sum() == 2835
    assert {k for k, use in zip(keys, timed) if use} == set(known_radar)
    assert np.array_equal(radar[timed], np.array([[known_radar[k]["R_" + a] for a in AXES]
                                                for k, use in zip(keys, timed) if use], float))
    c = Cohort()
    assert c.keys == keys
    fit = np.array([metadata[k]["gauge_fit_group"] == "1" for k in keys])
    ref = np.array([[number(metadata[k]["reference_" + s]) for s in ("easy", "hard")]
                    for k in keys])
    data = {name: np.array([float(gauge[k][name]) for k in keys]) for name in
            ("heads", "total", "default_total", "hard_poor_damage", "judge_rank",
             "easy_gain_per_head", "easy_tail_relief", "recovery_heads", "ending_contrast")}
    data["TOTAL_over_default"] = data["total"] / data["default_total"]
    data["held_contacts_dose"] = np.array([float(motions[k]["HeldContacts_dose"]) for k in keys])
    data["low_rec_pct"] = np.array([float(metadata[k]["low_rec_pct"]) for k in keys])
    gap = lamp[:, 1] - lamp[:, 0]
    peak8, peak6 = radar.max(1), radar[:, PRIMARY].max(1)
    top8 = np.array([AXES[i] for i in radar.argmax(1)])
    populations = {
        "all_6238": np.ones(len(keys), bool),
        "native_time_2835": timed,
        "no_native_time_3403": ~timed,
        "catalog_timed_2640": source == "timed",
        "catalog_summary_3598": source == "summary",
        "native_outside_gauge_fit_808": timed & ~fit,
    }

    def summarize(mask):
        return {
            "charts": int(mask.sum()), "title_linked_families": len(set(c.family[mask])),
            "native_time": int((mask & timed).sum()), "gauge_fit": int((mask & fit).sum()),
            "source_counts": dict(Counter(source[mask])),
            "radar": {a: stats(radar[mask, i]) for i, a in enumerate(AXES)},
            "peak8": stats(peak8[mask]), "peak6": stats(peak6[mask]),
            "EASY": stats(lamp[mask, 0]), "HARD": stats(lamp[mask, 1]), "HARD_minus_EASY": stats(gap[mask]),
            "top8_first_argmax": dict(Counter(top8[mask])),
            "total": stats(data["total"][mask]),
            "total_over_default": stats(data["TOTAL_over_default"][mask]),
            "ending_spike": int((mask & (late != 0)).sum()),
            "held_contact_positive": int((mask & (data["held_contacts_dose"] > 0)).sum()),
            "easy_above_hard": int((mask & (gap < 0)).sum()),
        }

    def bands(value, pop):
        return {name: summarize(pop & np.isfinite(value) & (value >= lo) & (value < hi))
                for name, lo, hi in BANDS}

    result = {
        "schema": "openlr2.coherence.catalog.v1", "model": "archived_S",
        "current_source_jack_fix_not_applied_to_archived_catalog": True,
        "actual_fits": 0, "source_hashes": source_hashes,
        "protocol_sha256": sha(HERE / "protocol.md"),
        "quantile_method": "numpy.quantile linear interpolation",
        "reference_semantics": "Previously used public recommendation targets; not new independent labels.",
        "within_model_correlation_is_not_independent_validation": True,
        "scope": {name: summarize(pop) for name, pop in populations.items()},
        "family_link_method": "Existing legacy title aliases and title normalization; not a new metadata audit.",
        "family_split_counts": dict(Counter(c.split)),
        "native_source_cross": dict(Counter(f"native={int(t)};source={s}" for t, s in zip(timed, source))),
        "bands": {}, "correlations": {}, "anchor_examples": {},
    }
    for j, name in enumerate(("EASY", "HARD")):
        result["bands"][name] = {
            "model_prediction": {p: bands(lamp[:, j], m) for p, m in populations.items()},
            "published_reference": {p: bands(ref[:, j], m) for p, m in populations.items()},
            "reference_missing": int((~np.isfinite(ref[:, j])).sum()),
        }
        for basis, value in (("model_prediction", lamp[:, j]), ("published_reference", ref[:, j])):
            for label, lo, hi, lower, upper in (("example_3_to_5", 3, 5, 100, 200),
                                                ("example_23_to_24", 23, 24, 700, 800)):
                select = np.isfinite(value) & (value >= lo) & (value <= hi)
                result["anchor_examples"][f"{name}/{basis}/{label}"] = {
                    "band_includes_both_endpoints": True, "not_a_target_or_pass_fail_gate": True,
                    **summarize(select),
                    "peak8_below_example": int((select & (peak8 < lower)).sum()),
                    "peak8_inside_example": int((select & (peak8 >= lower) & (peak8 <= upper)).sum()),
                    "peak8_above_example": int((select & (peak8 > upper)).sum()),
                }

    for p, m in populations.items():
        entries = {}
        for j, lamp_name in enumerate(("EASY", "HARD")):
            for prefix, values in (("predicted", lamp[:, j]), ("public_reference", ref[:, j])):
                entries[f"{prefix}_{lamp_name}"] = {
                    **{a: correlation(radar[m, i], values[m]) for i, a in enumerate(AXES)},
                    "peak8": correlation(peak8[m], values[m]),
                    "peak6": correlation(peak6[m], values[m]),
                }
        entries["predicted_gap"] = {k: correlation(v[m], gap[m]) for k, v in data.items()}
        entries["predicted_gap"]["ending_spike"] = correlation(late[m], gap[m])
        entries["EASY_vs_HARD"] = correlation(lamp[m, 0], lamp[m, 1])
        result["correlations"][p] = entries

    result["gap_observational_groups"] = {}
    for p, m in populations.items():
        groups = {"all": m, "ending_spike": m & (late != 0), "no_ending_spike": m & (late == 0),
                  "held_contacts_positive": m & (data["held_contacts_dose"] > 0),
                  "no_held_contacts": m & (data["held_contacts_dose"] == 0),
                  "TOTAL_below_default": m & (data["TOTAL_over_default"] < 1),
                  "TOTAL_at_or_above_default": m & (data["TOTAL_over_default"] >= 1)}
        result["gap_observational_groups"][p] = {k: summarize(v) for k, v in groups.items()}

    negative = {}
    for j, name in enumerate(("EASY", "HARD")):
        negative[name] = {"below_zero": summarize(lamp[:, j] < 0),
                          "equal_zero": summarize(lamp[:, j] == 0),
                          "below_one": summarize(lamp[:, j] < 1),
                          "negative_with_TOTAL_below50": int(((lamp[:, j] < 0) & (data["total"] < 50)).sum()),
                          "negative_with_public_reference": int(((lamp[:, j] < 0) & np.isfinite(ref[:, j])).sum())}
    result["low_end_and_inversions"] = {
        "negative_predictions": negative, "easy_above_hard": summarize(gap < 0),
        "inverted_gap": stats(gap[gap < 0]), "TOTAL_below50": summarize(data["total"] < 50),
        "negative_values_are_archived_predictions_not_clipped": True,
    }
    result["high_end_descriptive"] = {
        "axis_maximum": {a: scalar(radar[:, i].max()) for i, a in enumerate(AXES)},
        "axis_above1000": {a: int((radar[:, i] > 1000).sum()) for i, a in enumerate(AXES)},
        "unique_peak8": len(np.unique(peak8)),
        "most_common_peak8_display_counts": [int(n) for _, n in Counter(peak8).most_common(10)],
        "peak8_above1000": summarize(peak8 > 1000),
        "distribution_does_not_establish_dynamic_cap_absence": True,
    }

    # Public table membership is joined only by exact chart key, never by name.
    memberships = {k: {} for k in keys}
    table_hashes = {}
    for name in ("insane", "satellite", "stella", "overjoy"):
        p = tables / (name + ".json")
        table_hashes[name] = sha(p)
        for row in json.loads(p.read_text()):
            if (key := str(row.get("md5", "")).lower()) in memberships:
                memberships[key].setdefault(name, []).append(str(row.get("level", "")))
    result["table_snapshot_sha256"] = table_hashes
    result["overjoy_exact_memberships"] = {
        str(level): summarize(np.array([str(level) in memberships[k].get("overjoy", []) for k in keys]))
        for level in range(9)
    }

    def example(i):
        key = keys[i]
        return {"title": metadata[key]["title"], "chart_join_sha256": hashlib.sha256(key.encode()).hexdigest(),
                "table_membership": memberships[key], "source": str(source[i]), "native_time": bool(timed[i]),
                "heads": int(data["heads"][i]), "TOTAL": scalar(data["total"][i]),
                "gain_per_head": scalar(data["easy_gain_per_head"][i]), "ending_spike": int(late[i]),
                "EASY": scalar(lamp[i, 0]), "HARD": scalar(lamp[i, 1]), "gap": scalar(gap[i]),
                "radar": {a: scalar(radar[i, j]) for j, a in enumerate(AXES)},
                "peak8": scalar(peak8[i]), "top8": str(top8[i])}

    selected = []
    for i, k in enumerate(keys):
        title = metadata[k]["title"].casefold()
        if (title == "qualia" or title.startswith("qualia[") or "freedom dive" in title
                or "love & justice" in title or title == "xvoto" or "幽雅に咲かせ、墨染の桜" in title):
            selected.append(i)
    result["named_diagnostics"] = [example(i) for i in selected]

    # Post-hoc illustrations only; restrict to actual clocks and different families.
    def pairs_near(values, tolerance, contrast):
        ii = np.flatnonzero(timed & (lamp[:, 1] >= 1) & (lamp[:, 1] <= 28))
        ii = ii[np.argsort(values[ii], kind="stable")]
        candidates = []
        for pos, i in enumerate(ii):
            stop = np.searchsorted(values[ii], values[i] + tolerance, side="right")
            for j in ii[pos + 1:stop]:
                if c.family[i] == c.family[j]:
                    continue
                candidates.append((abs(float(contrast[i] - contrast[j])), int(i), int(j)))
        chosen, used = [], set()
        for delta, i, j in sorted(candidates, reverse=True):
            if i in used or j in used:
                continue
            chosen.append({"difference": scalar(delta), "a": example(i), "b": example(j)})
            used.update([i, j])
            if len(chosen) == 5:
                break
        return chosen

    result["posthoc_illustrations"] = {
        "not_validation_or_matched_causal_controls": True,
        "native_same_HARD_within0_02_largest_peak8_difference": pairs_near(lamp[:, 1], .020000001, peak8),
        "native_same_peak8_within0_2_largest_HARD_difference": pairs_near(peak8, .200000001, lamp[:, 1]),
    }

    # One row per original catalog chart, not one per layout or band.
    details = []
    for i, k in enumerate(keys):
        details.append({"md5": k, "family": str(c.family[i]), "split": str(c.split[i]),
                        "gauge_fit": bool(fit[i]), "reference_easy": scalar(ref[i, 0]),
                        "reference_hard": scalar(ref[i, 1]), **example(i)})
    write(private / "joined-private.json", details)
    result["private_join_sha256"] = sha(private / "joined-private.json")
    write(HERE / "aggregate.json", result)
    compact = {"scope": {k: {a: v[a] for a in ("charts", "title_linked_families", "native_time", "gauge_fit")}
                         for k, v in result["scope"].items()},
               "native_source_cross": result["native_source_cross"],
               "bands": {lamp_name: {basis: {band: {"charts": r["charts"], "peak8": r["peak8"],
                                                       "axis_median": {a: s.get("median") for a, s in r["radar"].items()}}
                                                     for band, r in by_pop["all_6238"].items()}
                                       for basis, by_pop in result["bands"][lamp_name].items()
                                       if basis != "reference_missing"}
                         for lamp_name in ("EASY", "HARD")},
               "correlations": result["correlations"],
               "named_diagnostics": result["named_diagnostics"]}
    write(HERE / "plot-data.json", compact)
    print(json.dumps({"charts": len(keys), "families": len(set(c.family)),
                      "aggregate_sha256": sha(HERE / "aggregate.json"),
                      "plot_data_sha256": sha(HERE / "plot-data.json"),
                      "native_source_cross": result["native_source_cross"],
                      "named_diagnostics": len(selected)}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private", type=Path, required=True)
    p.add_argument("--tables", type=Path, required=True)
    args = p.parse_args()
    run(args.private, args.tables)
