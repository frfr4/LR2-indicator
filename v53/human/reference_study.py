"""Fit action references at 24 player skills and compare to held-out actual lamp shortfalls."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from study import Cohort, MAPPING, actions, checked, official_entries, observations, outcomes, rank_test, stars
from demand import GROUPS
from observed import GRID
from reference import GRADES, local_weights, pressures, references

DEVICES = ("keyboard", "platter")
REPORT_GROUPS = ("all", *GROUPS)


def stratify(score, reliable, density_ids, count, wins):
    cells = []
    for density in range(5):
        training = (density_ids == density) & np.isfinite(score) & reliable
        if training.sum() < 20:
            continue
        low, high = np.quantile(score[training], [.25, .75])
        if low >= high:
            continue
        base = (density_ids == density) & np.isfinite(score)
        low_group = base & (score <= low)
        high_group = base & (score >= high)
        nl, nh = count[low_group].sum(), count[high_group].sum()
        if min(nl, nh) < 10:
            continue
        fl = nl - wins[low_group].sum()
        fh = nh - wins[high_group].sum()
        cells.append([density+1, float(low), float(high), int(nl), int(fl), int(nh), int(fh)])
    return cells


def pooled(cells):
    if not cells:
        return dict(cells=0, low_records=0, high_records=0)
    v = np.array(cells, dtype=float)
    nlow, flow, nhigh, fhigh = v[:, 3:].T
    weight = nlow*nhigh/(nlow+nhigh)
    l = np.average(flow/nlow, weights=weight)
    h = np.average(fhigh/nhigh, weights=weight)
    return dict(cells=len(v), low_records=int(nlow.sum()), high_records=int(nhigh.sum()),
                low_shortfall=round(l, 6), high_shortfall=round(h, 6), difference=round(h-l, 6))


def table(path, headers, rows):
    with path.open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(headers)
        writer.writerows(rows)


def run(entries, mapping_path, archive, out):
    c = Cohort()
    features, groups, keyboard, platter = actions(c.motion)
    mapping = np.array(json.loads(checked(mapping_path, MAPPING)))
    official = official_entries(entries)
    obs = observations(archive, c)
    density = c.motion[:, 22]  # key heads per second in the busiest four seconds
    grid_grade = np.floor(stars(GRID, mapping) + .5).astype(int)
    out.mkdir(exist_ok=True, parents=True)
    ref_rows, cell_rows, support_rows = [], [], []
    summary = {}
    for gauge in ("hard", "easy"):
        (training, testing), slope, anchor = outcomes(c, official, obs, gauge)
        train, spent, _ = training
        test, wins, players = testing
        n, success = train.sum(1), spent.sum(1)
        reliable = (n >= 30) & (success >= 3) & (n-success >= 3)
        weights = local_weights(train, spent, reliable, mapping)
        cuts = np.quantile(density[reliable], [.2, .4, .6, .8])
        density_ids = np.searchsorted(cuts, density, side="right")
        gauge_report = dict(reference_anchors=anchor, development_reliable=int(reliable.sum()),
                            heldout_players=players, heldout_charts=int((test.sum(1)>0).sum()),
                            heldout_records=int(test.sum()), four_second_density_cuts=cuts.tolist(), scenarios={})
        for device, raw in zip(DEVICES, (keyboard, platter)):
            refs, quantiles, effective = references(raw, weights)
            by_group = defaultdict(list)
            specialist = {}
            for i, grade in enumerate(GRADES):
                for j, feat in enumerate(features):
                    q, r = quantiles[i, j], refs[i, j]
                    ref_rows.append([gauge, device, grade, groups[j], feat,
                                     round(effective[i,j], 6),
                                     format(q, ".12g") if np.isfinite(q) else "",
                                     format(r, ".12g") if np.isfinite(r) else ""])
                axis, _ = pressures(raw, groups, refs[i])
                scores = np.column_stack((np.max(axis, axis=1), axis))
                counts = test[:, grid_grade == grade].sum(1)
                passed = wins[:, grid_grade == grade].sum(1)
                valid = np.isfinite(scores[:, 0])
                support_rows.append([gauge, device, grade, int((weights[:,i]>0).sum()),
                                     int(np.isfinite(refs[i]).sum()), len(features),
                                     int(valid.sum()), int(counts.sum()), int(counts[valid].sum())])
                if grade == 15:
                    # Only complete primary profiles enter the specialist ranking.
                    primary = [GROUPS.index(s) for s in ("NOTES","JACK","CHORD","DELAY","SCRATCH","TECH")]
                    eligible = np.isfinite(axis[:, primary]).all(1)
                    specialist = rank_test(c, axis, eligible)
                for k, group in enumerate(REPORT_GROUPS):
                    cells = stratify(scores[:,k], reliable, density_ids, counts, passed)
                    by_group[group].extend(cells)
                    cell_rows.extend([gauge, device, grade, group, *row] for row in cells)
            gauge_report["scenarios"][device] = dict(
                matched_shortfall={g: pooled(by_group[g]) for g in REPORT_GROUPS},
                specialist_at_fixed_skill_15_n_top1_top2=specialist)
        summary[gauge] = gauge_report
    table(out/"motion-reference.csv", ["lamp","scenario","reference_skill","group","feature","effective_charts",
                                       "raw_positive_p90","monotone_reference"], ref_rows)
    table(out/"skill-support.csv", ["lamp","scenario","reference_skill","frontier_charts","supported_features",
                                    "total_features","complete_charts","heldout_records","complete_heldout_records"], support_rows)
    table(out/"matched-cells.csv", ["lamp","scenario","reference_skill","group","density_quintile","low_cut","high_cut",
                                    "low_records","low_shortfalls","high_records","high_shortfalls"], cell_rows)
    (out/"reference-validation.json").write_text(json.dumps(summary, indent=2)+"\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("entries","mapping","archive","out"):
        cli.add_argument(name, type=Path)
    args = cli.parse_args()
    run(args.entries, args.mapping, args.archive, args.out)
