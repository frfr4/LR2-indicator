"""Join already executed native originals to the frozen public references.

This is a new aggregation of old evaluations, with zero native executions/fits.
python -B .../fresh-native.py --native PRIVATE/native/unique-originals.json
    --catalog-join PRIVATE/catalog/joined-private.json --private PRIVATE/evidence
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from audit import HERE, REPO, band_rows, cents, rounded, summarize


def load(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def paired(rows, lamp):
    rows = [r for r in rows if r["reference_" + lamp] is not None]
    if not rows:
        return {"n": 0}
    y = np.array([r["reference_" + lamp] for r in rows])
    old = np.array([r["archived_" + lamp] for r in rows])
    new = np.array([r["S_" + lamp] for r in rows])
    e0, e1 = abs(old - y), abs(new - y)
    limit = np.where(y < 2500, 30, 20)
    eligible = y <= 2800
    p0, p1 = (e0 < limit) & eligible, (e1 < limit) & eligible
    return {"n": len(rows), "families": len({r["family"] for r in rows}),
            "changed_display_predictions": int((new != old).sum()),
            "max_abs_prediction_change": rounded(np.abs(new - old).max() / 100),
            "archived_mae": rounded(e0.mean() / 100), "native_mae": rounded(e1.mean() / 100),
            "paired_mae_delta_native_minus_archived": rounded((e1 - e0).mean() / 100),
            "improved_absolute_error": int((e1 < e0).sum()), "worsened_absolute_error": int((e1 > e0).sum()),
            "unchanged_absolute_error": int((e1 == e0).sum()),
            "archived_strict_pass": int(p0.sum()), "native_strict_pass": int(p1.sum()),
            "pass_to_fail": int((p0 & ~p1).sum()), "fail_to_pass": int((~p0 & p1).sum())}


def joint(rows):
    rows = [r for r in rows if r["reference_easy"] is not None and r["reference_hard"] is not None]
    if not rows:
        return {"n": 0}
    error = np.array([[(r["S_" + g] - r["reference_" + g]) / 100 for g in ("easy", "hard")] for r in rows])
    good = [all(abs(r["S_" + g] - r["reference_" + g]) < (30 if r["reference_" + g] < 2500 else 20)
                and r["reference_" + g] <= 2800 for g in ("easy", "hard")) for r in rows]
    return {"n": len(rows), "families": len({r["family"] for r in rows}),
            "both_strict_pass": sum(good), "either_strict_fail": len(rows) - sum(good),
            "both_strict_pass_rate": rounded(np.mean(good)),
            "gap_mae": rounded(np.abs(error[:, 1] - error[:, 0]).mean())}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--native", type=Path, required=True)
    p.add_argument("--catalog-join", type=Path, required=True)
    p.add_argument("--private", type=Path, required=True)
    args = p.parse_args()
    if args.private.resolve().is_relative_to(REPO):
        p.error("--private belongs outside Git")
    native = load(args.native)
    catalog = load(args.catalog_join)
    anchor = load(HERE.parent / "catalog/native-archive-join.json")
    cat_anchor = load(HERE.parent / "catalog/aggregate.json")
    assert sha(args.native) == anchor["native_input_sha256"]
    assert sha(args.catalog_join) == cat_anchor["private_join_sha256"]
    assert len(native) == len({r["md5"] for r in native}) == 1007
    assert len(catalog) == len({r["md5"] for r in catalog}) == 6238
    mapping = {r["md5"]: r for r in catalog}
    rows = []
    missing = []
    for n in native:
        assert n["order"] == "1234567" and n["rate"] == 1
        assert n["lamps_s"] == n["lamps_candidate"]
        assert n["gauge_unrounded_s"] == n["gauge_unrounded_candidate"]
        c = mapping.get(n["md5"])
        if c is None:
            missing.append(n["md5"])
            continue
        group = "confirmed_timed" if c["source"] == "timed" else (
            "provisional_with_original_time" if c["native_time"] else "summary_no_archived_time")
        out = {"md5": n["md5"], "family": c["family"], "development": c["gauge_fit"],
               "catalog_source": c["source"], "archive_state": group}
        for i, g in enumerate(("easy", "hard")):
            out["reference_" + g] = cents(str(c["reference_" + g])) if c["reference_" + g] is not None else None
            out["archived_" + g] = cents(str(c[g.upper()]))
            out["S_" + g] = cents(str(n["lamps_candidate"][i]))
            out["native_unrounded_" + g] = n["gauge_unrounded_candidate"][i]
        if group == "confirmed_timed":
            assert out["S_easy"] == out["archived_easy"] and out["S_hard"] == out["archived_hard"]
        if group == "summary_no_archived_time":
            assert out["reference_easy"] is None and out["reference_hard"] is None
        rows.append(out)
    assert len(rows) == anchor["exact_key_joined"] == 920 and len(missing) == 87
    dev = [r for r in rows if r["development"]]
    outside = [r for r in rows if not r["development"]]
    assert not {r["family"] for r in dev} & {r["family"] for r in outside}
    groups = {"all_reference_matched_including_training": rows,
              "in_sample_development_not_generalization": dev,
              "outside_fitted_families_reused_evaluation": outside}
    report = {
        "schema": "radar-clear-fresh-native-reference-1",
        "meaning": "Reaggregation of native original-clock results already executed in this session, joined to previously used public recommendation references. No new independent validation.",
        "new_native_executions": 0, "new_fits": 0, "new_independent_human_evaluations": 0,
        "native_originals": len(native), "archive_exact_key_joined": len(rows), "not_in_reference_source_catalog": len(missing),
        "archive_state_counts": {g: sum(r["archive_state"] == g for r in rows) for g in (
            "confirmed_timed", "provisional_with_original_time", "summary_no_archived_time")},
        "reference_metrics": {group: {g: summarize(rs, g, 5000) for g in ("easy", "hard")} for group, rs in groups.items()},
        "outside_reference_bands": {g: band_rows(outside, g) for g in ("easy", "hard")},
        "outside_pairwise_native_vs_archive_same_charts": {g: paired(outside, g) for g in ("easy", "hard")},
        "all_pairwise_native_vs_archive_same_charts": {g: paired(rows, g) for g in ("easy", "hard")},
        "outside_by_archive_state": {group: {g: summarize([r for r in outside if r["archive_state"] == group], g)
                                             for g in ("easy", "hard")}
                                     for group in ("confirmed_timed", "provisional_with_original_time", "summary_no_archived_time")},
        "outside_paired_easy_hard": joint(outside),
        "verification": {"deduplicated_native_originals": True, "native_original_order_rate": True,
                         "native_join_sha_matches_catalog_audit": True, "catalog_private_join_sha_matches_aggregate": True,
                         "JACK_only_change_preserves_all_1007_lamps_raw_and_display": True,
                         "confirmed_timed_lamps_match_archive": True, "development_outside_family_overlap": 0},
        "source_sha256": {"native_unique_originals": sha(args.native), "catalog_join": sha(args.catalog_join),
                          "native_archive_join_result": sha(HERE.parent / "catalog/native-archive-join.json"),
                          "catalog_aggregate": sha(HERE.parent / "catalog/aggregate.json"),
                          "frozen_archived_evidence": sha(HERE / "summary.json"),
                          "aggregation_helper": sha(HERE / "audit.py")},
        "limitations": [
            "The native sample was mostly selected for NOTES/DELAY/JACK studies and is not a random chart population.",
            "Development and outside-fitting groups use the existing S family definitions; outside groups have already been examined many times.",
            "The references are frozen historical Walkure recommendations, not current service values or noiseless human truth.",
            "87 originals outside the archived reference catalog have unavailable reference provenance here; this does not mean they are globally unrated.",
            "The 291 summary-only originals have no reference in the archived source, so their changed predictions do not establish accuracy improvement.",
            "Family bootstrap covers fixed-model sample variation only, not model selection, reference uncertainty, or equipment effects.",
            "Displayed predictions are compared to displayed two-decimal references. Raw native values are retained privately for provenance, not assigned more precise truth.",
            "This subset's MAE must not be compared with all archived 258/255 charts as a model improvement; only the same-chart paired comparison is comparable.",
        ],
    }
    args.private.mkdir(parents=True, exist_ok=True)
    target = args.private / "fresh-native-private.json"
    target.write_text(json.dumps({"joined": rows, "not_in_archive_reference_catalog": missing}, ensure_ascii=False, indent=2) + "\n")
    report["private_join_sha256"] = sha(target)
    (HERE / "fresh-native.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"outside": report["reference_metrics"]["outside_fitted_families_reused_evaluation"],
                      "paired": report["outside_pairwise_native_vs_archive_same_charts"],
                      "joint": report["outside_paired_easy_hard"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
