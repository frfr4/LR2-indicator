"""Audit one preregistered JACK display-unit factor on the archived S catalog.

This script does not fit, choose a factor, alter calculator inputs, or write a
product catalog. Per-chart output and the reused historical judgments stay in
the explicitly supplied directory outside the repository. aggregate.json is
safe to review separately: it contains counts and source hashes, not chart IDs.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from decimal import Decimal, ROUND_HALF_UP
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics


FACTOR = Decimal("0.97")
CENT = Decimal("0.01")
AXES = ("NOTES", "TECH", "DELAY", "JACK", "CHORD", "STAMINA", "SCRATCH", "SOF-LAN")
SIX = (0, 1, 2, 3, 4, 6)
REPO = Path(__file__).resolve().parents[2]
SOURCES = {
    "catalog": "v53/fingering/results/charts-v53s.tsv.gz",
    "raw_speed": "v53/balance/results/speed.tsv.gz",
    "prior_primary": "v53/review/round1.tsv",
    "jack_specialists": "v53/returns/results/specialists.tsv",
    "lamps": "v53/balance/results/lamps.tsv.gz",
    "cadence_metadata": "v53/cadence/results/all.tsv.gz",
    "ruler_and_axes": "v53/balance/results/axes.tsv.gz",
    "layout_controls": "v53/fingering/results/controls.tsv",
    "player_pairs": "v53/returns/results/player-pairs.tsv",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path, header: bool = True):
    op = gzip.open if path.suffix == ".gz" else open
    with op(path, "rt", encoding="utf-8-sig", newline="") as stream:
        return list((csv.DictReader if header else csv.reader)(stream, delimiter="\t"))


def write_once(path: Path, value):
    data = (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Refusing to replace an existing audit: {path.name}")
    else:
        path.write_bytes(data)


def cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def leaders(value, axes=SIX):
    high = max(value[i] for i in axes)
    return tuple(AXES[i] for i in axes if value[i] == high)


def argmax(value, axes=SIX):
    return AXES[max(axes, key=lambda i: value[i])]


def metrics(values):
    if not values:
        return {"n": 0}
    x = sorted(float(v) for v in values)
    return {"n": len(x), "mean": statistics.fmean(x), "median": statistics.median(x),
            "min": x[0], "max": x[-1]}


def error_metrics(values):
    out = metrics([abs(v) for v in values])
    if values:
        out["mean_signed_error"] = statistics.fmean(float(v) for v in values)
        out["over100"] = sum(abs(v) > 100 for v in values)
    return out


def grouped_summary(keys, before, after, lower, upper, raw, reference):
    keys = list(keys)
    out = {"charts": len(keys), "raw_jack_8_decimal_available": sum(k in raw for k in keys),
           "catalog_display_only": sum(k not in raw for k in keys),
           "candidate_last_cent_not_resolved": sum(lower[k][3] != upper[k][3] for k in keys),
           "jack_before": metrics([before[k][3] for k in keys]),
           "jack_after": metrics([after[k][3] for k in keys]),
           "jack_change": metrics([after[k][3] - before[k][3] for k in keys]),
           "jack_display_decreased": sum(after[k][3] < before[k][3] for k in keys),
           "jack_display_increased": sum(after[k][3] > before[k][3] for k in keys),
           "peak8_change": metrics([max(after[k]) - max(before[k]) for k in keys])}
    for name, axes in (("six_movement_axes", SIX), ("eight_axes", tuple(range(8)))):
        transitions = Counter()
        changed = changed_argmax = possible_low = possible_high = uncertain = 0
        for k in keys:
            a, b = leaders(before[k], axes), leaders(after[k], axes)
            changed += a != b
            changed_argmax += argmax(before[k], axes) != argmax(after[k], axes)
            if a != b:
                transitions["+".join(a) + " -> " + "+".join(b)] += 1
            lo, hi = leaders(lower[k], axes), leaders(upper[k], axes)
            possible_low += min(a != lo, a != hi)
            possible_high += max(a != lo, a != hi)
            uncertain += lo != hi
        out[name] = {
            "leader_set_changes": changed, "first_argmax_changes": changed_argmax,
            "leader_change_count_rounding_interval": [possible_low, possible_high],
            "candidate_leader_set_unresolved_by_rounding": uncertain,
            "transitions": dict(sorted(transitions.items())),
            "S_leading_sets": dict(sorted(Counter("+".join(leaders(before[k], axes)) for k in keys).items())),
            "candidate_leading_sets": dict(sorted(Counter("+".join(leaders(after[k], axes)) for k in keys).items())),
        }
    known = [k for k in keys if k in reference]
    if known:
        out["known_hard_whole_chart_peak_proxy"] = {
            "meaning": "Archived HARD-derived ruler versus highest of eight axes; not a JACK target.",
            "charts": len(known),
            "S": error_metrics([max(before[k]) - reference[k] for k in known]),
            "candidate": error_metrics([max(after[k]) - reference[k] for k in known]),
            "closer": sum(abs(max(after[k]) - reference[k]) < abs(max(before[k]) - reference[k]) for k in known),
            "farther": sum(abs(max(after[k]) - reference[k]) > abs(max(before[k]) - reference[k]) for k in known),
        }
    return out


def primary_metrics(rows, prediction):
    result = Counter()
    pair_n = pair_ok = 0
    for row in rows:
        value = prediction[row["md5"]]
        primary = set(row["primary"].split("+")) - {""}
        secondary = set(row["secondary"].split("+")) - {""}
        high = max(value[i] for i in SIX)
        strong = {AXES[i] for i in SIX if value[i] >= Decimal("0.8") * high}
        result["any_named_tied_first"] += bool(primary.intersection(leaders(value)))
        result["legacy_first_argmax_named"] += argmax(value) in primary
        result["all_named_primary_in_80pct_strong_set"] += primary <= strong
        result["strong_set_within_primary_or_secondary"] += primary <= strong <= primary | secondary
        for a in primary:
            for b in secondary:
                pair_n += 1
                pair_ok += value[AXES.index(a)] > value[AXES.index(b)]
    result.update({"charts": len(rows), "primary_secondary_pairs": pair_n,
                   "primary_above_secondary_pairs": pair_ok})
    return dict(result)


def specialists_metrics(keys, prediction):
    ranks = [1 + sum(prediction[k][i] > prediction[k][3] for i in SIX) for k in keys]
    return {"charts": len(keys), "jack_tied_top1": sum(r == 1 for r in ranks),
            "jack_top2": sum(r <= 2 for r in ranks),
            "jack_within80pct": sum(prediction[k][3] >= Decimal("0.8") * max(prediction[k][i] for i in SIX) for k in keys)}


def main(output: Path):
    output = output.resolve()
    if output.is_relative_to(REPO):
        raise ValueError("Audit output must be outside the Git repository")
    output.mkdir(parents=True, exist_ok=True)
    source_paths = {k: REPO / v for k, v in SOURCES.items()}
    source_hashes = {k: {"file": SOURCES[k], "sha256": sha(p)} for k, p in source_paths.items()}
    declaration = {"candidate": "JACK-only final displayed unit calibration", "factor": str(FACTOR),
                   "basis": "User feedback: slight overall JACK overrating; factor chosen before this audit.",
                   "factor_is_not_an_estimated_human_optimum": True,
                   "other_candidate_factors_evaluated": [], "actual_fits": 0,
                   "sources": source_hashes}
    write_once(output / "preregistered.json", declaration)

    catalog_rows = read(source_paths["catalog"], False)
    catalog = {r[0]: r for r in catalog_rows}
    assert len(catalog) == len(catalog_rows) == 6238
    assert all(len(r) == 15 for r in catalog_rows)
    before = {k: tuple(Decimal(x) for x in row[1:9]) for k, row in catalog.items()}
    assert all(x.is_finite() and x >= 0 and x == cents(x) for v in before.values() for x in v)
    speed = read(source_paths["raw_speed"])
    assert len({r["md5"] for r in speed}) == len(speed) == 2835
    raw = {r["md5"]: Decimal(r["native_100_JACK"]) for r in speed}
    assert set(raw) <= set(before)
    assert all(cents(v) == before[k][3] for k, v in raw.items())
    assert all(cents(Decimal(r["native_100_CHORD"])) == before[r["md5"]][4] for r in speed)
    after, lower, upper = {}, {}, {}
    for k, value in before.items():
        center = raw.get(k, value[3])
        uncertainty = Decimal("0.000000005") if k in raw else Decimal("0.005")
        for target, x in ((after, center), (lower, max(Decimal(0), center - uncertainty)),
                          (upper, center + uncertainty)):
            target[k] = (*value[:3], cents(FACTOR * x), *value[4:])
        assert after[k][3] <= value[3]

    metadata = {r["md5"]: r for r in read(source_paths["cadence_metadata"])}
    assert set(metadata) == set(raw)
    lamps = {r["md5"]: r for r in read(source_paths["lamps"])}
    assert set(lamps) == set(catalog)
    hard = {k: Decimal(r["reference_hard"]) for k, r in lamps.items() if r["reference_hard"] not in ("", "NA")}
    axes = {r["md5"]: r for r in read(source_paths["ruler_and_axes"])}
    assert set(axes) == set(raw)
    assert all(tuple(Decimal(r["R_" + a]) for a in AXES) == before[k] for k, r in axes.items())
    reference = {k: Decimal(r["ref_peak"]) for k, r in axes.items() if r["ref_peak"]}
    assert set(reference) == set(hard) and len(hard) == 1236

    summary = lambda keys: grouped_summary(keys, before, after, lower, upper, raw, reference)
    results = dict(declaration)
    results["schema"] = "jack-unit-public-aggregate-v1"
    results["catalog_layout"] = {"header": False, "columns": ["md5", *AXES,
        "late", "shortfall", "poor_loss", "hard", "easy", "source"],
        "source_counts": dict(Counter(r[-1] for r in catalog_rows)),
        "raw_precision": "Archived native JACK/CHORD rounded to eight decimal places; all 2835 match S cents.",
        "raw_rows_marked_summary": sum(catalog[k][-1] == "summary" for k in raw),
        "display_only_rule": "Use archived S cents as interval center; report conservative candidate-cent/leader bounds.",
        "no_hidden_raw_recovery": True}
    results["all_catalog"] = summary(catalog)
    results["raw_2835"] = summary(raw)
    results["display_only_3403"] = summary(k for k in catalog if k not in raw)
    results["by_source"] = {name: summary(k for k in catalog if catalog[k][-1] == name) for name in ("timed", "summary")}
    bands = (("HARD_1_to_below4", 1, 4), ("HARD_4_to_below6", 4, 6),
             ("HARD_6_to_below15", 6, 15), ("HARD_15_to_below24", 15, 24),
             ("HARD_24_to_below26", 24, 26), ("HARD_26_to_below27", 26, 27),
             ("HARD_27_plus", 27, math.inf))
    results["by_published_hard"] = {name: summary(k for k, v in hard.items() if lo <= v < hi) for name, lo, hi in bands}
    results["by_published_hard"]["HARD_unknown"] = summary(k for k in catalog if k not in hard)
    results["overjoy_known_membership_in_raw_cohort"] = {str(i): summary(k for k, v in metadata.items() if v["oj"] == str(i)) for i in range(9)}

    ballots = read(source_paths["prior_primary"])
    assert len(ballots) == 101 and len({r["md5"] for r in ballots}) == 101
    assert all(r["md5"] in raw for r in ballots)
    ballots = [r for r in ballots if r["primary"]]
    assert len(ballots) == 97
    groups = {"all_explicit_primary": ballots,
              "single_jack_primary": [r for r in ballots if r["primary"] == "JACK"],
              "any_jack_primary": [r for r in ballots if "JACK" in r["primary"].split("+")],
              "joint_primary": [r for r in ballots if "+" in r["primary"]]}
    results["prior_public_round1"] = {
        "meaning": "Previously seen historical six-axis primary/support labels; not a new accuracy sample or latest private revisions.",
        "abstentions_excluded": 4,
        "groups": {name: {"S": primary_metrics(rows, before), "candidate": primary_metrics(rows, after),
                          "changes": summary(r["md5"] for r in rows)} for name, rows in groups.items()}}
    specialist_rows = read(source_paths["jack_specialists"])
    keys = [r["md5"] for r in specialist_rows]
    assert len(set(keys)) == len(keys) == 47 and set(keys) <= set(raw)
    assert all(r["specialist"] == "JACK" for r in specialist_rows)
    results["known_jack_specialist47"] = {
        "meaning": "Previously used specialist-table membership; weak role evidence, not JACK absolute-score truth.",
        "S": specialists_metrics(keys, before), "candidate": specialists_metrics(keys, after), "changes": summary(keys)}

    archived_speed = {}
    for method in ("native", "redecoded", "integral"):
        values = [[Decimal(row[f"{method}_{rate}_JACK"]) for rate in (98, 100, 102)] for row in speed]
        pairs = [(a, b) for row in values for a, b in zip(row, row[1:])]
        archived_speed[method] = {"pairs": len(pairs), "S_unrounded_decreases": sum(b < a for a, b in pairs),
            "candidate_unrounded_decreases": sum(FACTOR * b < FACTOR * a for a, b in pairs),
            "candidate_positive_to_flat": sum(a > 0 and FACTOR * b == FACTOR * a for a, b in pairs),
            "minimum_candidate_increase": float(min(FACTOR * (b - a) for a, b in pairs))}
    results["archived_speed_recalculation"] = {"meaning": "Arithmetic on the existing 98/100/102 data, not newly replayed charts or independent samples.", "methods": archived_speed}

    controls = read(source_paths["layout_controls"])
    by_control = {}
    for row in controls:
        if "_" in row["case"]:
            name, bpm = row["case"].rsplit("_", 1)
            if bpm.isdigit():
                by_control.setdefault((name, row["order"]), []).append((int(bpm), Decimal(row["JACK"])))
    control_pairs = [(a[1], b[1]) for group in by_control.values() for a, b in zip(sorted(group), sorted(group)[1:])]
    results["archived_six_layout_controls"] = {
        "rows": len(controls), "motif_layout_speed_groups": len(by_control), "adjacent_speed_pairs": len(control_pairs),
        "orders": sorted({r["order"] for r in controls}),
        "candidate_jack_decreases": sum(FACTOR * b < FACTOR * a for a, b in control_pairs),
        "device_evidence": "Archived kb/controller effort columns are unaffected inputs; they are not separately human-rated JACK outputs.",
        "not_a_new_native_or_device_replay": True}

    pairs = read(source_paths["player_pairs"])
    joined = [r for r in pairs if r["costly"] in before and r["comparison"] in before]
    player_summary = {"archived_pairs": len(pairs), "exact_md5_joined_pairs": len(joined),
        "meaning": "Existing aggregate same-player HARD differences support whole-chart order only; no individual records recovered."}
    for name, prediction in (("S", before), ("candidate", after)):
        gaps = [max(prediction[r["costly"]]) - max(prediction[r["comparison"]]) for r in joined]
        # The archived column is comparison-clear minus costly-clear: positive
        # means costly is harder, so a positive predicted peak gap agrees.
        differences = [Decimal(r["clear_difference"]) for r in joined]
        player_summary[name] = {"strict_direction_agreement": sum(a * b > 0 for a, b in zip(gaps, differences)),
                                "predicted_ties": sum(a == 0 for a in gaps)}
    results["known_player_pair_proxy"] = player_summary
    results["preservation"] = {"changed_product_files": 0, "other_seven_axes_changed": 0,
        "source_actions_changed": 0, "tempo_or_contact_changed": 0, "easy_hard_changed": 0,
        "note": "Preservation is by this arithmetic candidate definition, not a new native binary comparison."}
    results["limits"] = [
        "The factor was fixed before this audit, not selected by these results; actual fits are zero.",
        "Most rows are only archived display values. Exact source-native replay remains separate.",
        "Known historical panels were already used by the project and are not independent new validation.",
        "A final unit factor preserves relative JACK ordering and any existing classification/pressure-attribution defects.",
        "Six layouts and two device assumptions repeat one chart; they are not independent human observations.",
        "Overjoy membership is available here only for the archived 2835-row raw cohort; missing membership is not a negative label.",
    ]
    write_once(output / "aggregate.json", results)
    detail = {k: {"catalog_source": catalog[k][-1], "raw_8_decimal_available": k in raw,
        "raw_jack": str(raw[k]) if k in raw else None,
        "S": {a: str(v) for a, v in zip(AXES, before[k])},
        "candidate": {a: str(v) for a, v in zip(AXES, after[k])},
        "candidate_jack_cent_interval": [str(lower[k][3]), str(upper[k][3])]} for k in catalog}
    write_once(output / "per-chart-private.json", detail)
    write_once(output / "known-primary-private.json", [
        {"md5": r["md5"], "primary": r["primary"], "secondary": r["secondary"],
         "S_leaders": leaders(before[r["md5"]]), "candidate_leaders": leaders(after[r["md5"]])} for r in ballots])
    print(json.dumps({"factor": str(FACTOR), "actual_fits": 0,
        "aggregate_sha256": sha(output / "aggregate.json"),
        "catalog": results["all_catalog"],
        "public_round1": {k: {m: v[m] for m in ("S", "candidate")} for k, v in results["prior_public_round1"]["groups"].items()},
        "specialists": {k: results["known_jack_specialist47"][k] for k in ("S", "candidate")},
        "player_pairs": player_summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_output", type=Path)
    main(parser.parse_args().private_output)
