"""Summarize measured tradeoffs; no fitted difficulty, player claims, or strategy winner."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
from statistics import median


def summarize(directory, manifest):
    rows = list(csv.DictReader((directory/"scenarios.tsv").open(), delimiter="\t"))
    cohort = json.loads(manifest.read_text())
    rejected = json.loads((directory/"rejected.json").read_text())
    key = lambda r:(r["md5"], r["section"], r["rate"])
    exact = {key(r):r for r in rows if r["method"] == "exact"}
    zero = [r for r in rows if r["jitter_ms"] == "0"]
    summaries = {}
    for method in sorted({r["method"] for r in rows}):
        all_cases = [r for r in rows if r["method"] == method]
        selected = [r for r in zero if r["method"] == method and key(r) in exact]
        result = dict(conditions=len(all_cases), no_jitter_pairs_with_exact=len(selected),
                      hard_without_bad_or_poor=sum(all(int(r["hard_"+g]) == 0 for g in ("bad", "miss_poor", "empty_poor", "unjudged")) for r in all_cases),
                      hard_failed=sum(r["hard_failed"] == "True" for r in all_cases),
                      intentionally_merged_repeated_heads=sum(int(r["merged_repeated_heads"]) > 0 for r in all_cases),
                      remainder_not_all_pg=sum(int(r["easy_scheduled_suffix_non_pg"]) > 0 for r in all_cases),
                      fewer_key_groups=sum(int(r["key_groups"]) < int(exact[key(r)]["key_groups"]) for r in selected))
        for device in ("keys", "pad"):
            metric = "warmed_"+device+"_effort_fourth_median"
            ratios = [float(r[metric])/float(exact[key(r)][metric]) for r in selected]
            result[device+"_effort_larger"] = sum(ratio > 1+1e-10 for ratio in ratios)
            result[device+"_effort_ratio_median"] = median(ratios) if ratios else None
            result[device+"_fewer_groups_but_effort_larger"] = sum(
                int(r["key_groups"]) < int(exact[key(r)]["key_groups"]) and
                float(r[metric]) > float(exact[key(r)][metric])+1e-10 for r in selected)
        summaries[method] = result
    examples = []
    for r in zero:
        if r["md5"] != "7dadc443b149a5f33d8e595dd94b66ec" or r["rate"] != "1.0":
            continue
        examples.append({k:r[k] for k in ("section", "method", "original_key_heads", "key_groups",
                         "merged_repeated_heads", "hard_minimum", "hard_end", "hard_bad", "hard_miss_poor",
                         "warmed_keys_effort_fourth_median", "warmed_pad_effort_fourth_median",
                         "engine_good_margin_ms")})
    result = dict(adoption="keep_v53S", fit_count=0, observed_player_runs=0,
                  charts=len(cohort["charts"]), ranges=sum(len(c["ranges"]) for c in cohort["charts"]),
                  table_levels=[dict(table=c["table"], level=c["level"], md5=c["md5"]) for c in cohort["charts"] if c["role"] == "comparison"],
                  measured_conditions=len(rows), rejected_conditions=len(rejected),
                  rejected_reasons=dict(Counter(r["reason"] for r in rejected)),
                  methods=summaries, paparazzi_original_rate=examples,
                  interpretation=["These are prescribed virtual input conditions, not independent play samples.",
                                  "S effort is an existing proxy, not a validated strategy-selection objective.",
                                  "Fewer key groups may increase simultaneous grip cost in that proxy.",
                                  "Exact-timed remainder inputs may still receive non-PG judgement after a shifted passage.",
                                  "No EASY/HARD absolute-error or new radar-accuracy estimate is available."])
    (directory/"summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("paparazzi_original_rate", "table_levels", "interpretation")}, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    summarize(args.results, args.manifest)
