"""같은 실제 7키 차분의 동속·동수 구절을 찾아 원곡당 한 쌍씩 비교한다."""
import argparse
from collections import defaultdict
import csv
import hashlib
import itertools
import json
from pathlib import Path
import statistics
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "matched"))
from collect import boundary

TESTS = [
    ("fixed", "handoff", "chord_core"), ("fixed", "anchor", "chord_core"),
    ("anchor", "handoff", "long_anchor"), ("anchor", "disjoint", "long_anchor"),
    ("handoff", "anchor", "short_handoff"), ("handoff", "disjoint", "short_handoff"),
]


def compare(table, eligible):
    clocks = defaultdict(lambda: defaultdict(list))
    totals = defaultdict(set)
    for row in table:
        key = row["md5"], int(row["clock_us"])
        clocks[key][row["class"]].append(row)
        totals[row["class"]].add(eligible[row["md5"]]["family"])
    results = []
    for positive, control, field in TESTS:
        unique = {}
        matched_charts = set()
        for (chart, clock), classes in sorted(clocks.items()):
            family = eligible[chart]["family"]
            if chart in matched_charts:
                continue
            # 같은 차분에서 관측 구간이 겹치지 않는 첫 쌍을 고정한다.
            pair = next(((a, b) for a, b in itertools.product(classes[positive], classes[control])
                         if float(a["last"]) < float(b["first"]) or float(b["last"]) < float(a["first"])), None)
            if not pair:
                continue
            matched_charts.add(chart)
            if family not in unique:
                unique[family] = pair
        delta, clock_diff = [], []
        for a, b in unique.values():
            delta.append(float(a[field]) - float(b[field]))
            low = min(float(a["min_dt"]), float(b["min_dt"]))
            high = max(float(a["max_dt"]), float(b["max_dt"]))
            clock_diff.append((high - low) * 1000)
        results.append({"positive": positive, "control": control, "measure": field,
                        "charts": len(matched_charts), "families": len(unique),
                        "up": sum(d > 1e-9 for d in delta), "tie": sum(abs(d) <= 1e-9 for d in delta),
                        "down": sum(d < -1e-9 for d in delta),
                        "median_difference": statistics.median(delta) if delta else None,
                        "max_interval_span_ms": max(clock_diff, default=None)})
    # 같은 곡 안에서 찾기 어려웠던 모양을 다른 원곡의 동일 간격과도 대조한다.
    # 원래의 차분 내 비교와 다른 분모로 보고하며 원곡의 양쪽 재사용을 막는다.
    by_type = defaultdict(lambda: defaultdict(dict))
    for (md, clock), classes in sorted(clocks.items()):
        fam = eligible[md]["family"]
        for typ, samples in classes.items():
            if samples:
                by_type[typ][clock].setdefault(fam, samples[0])
    cross = []
    for positive, control, field in TESTS:
        used = set()
        diffs = []
        for clock, left in sorted(by_type[positive].items()):
            right = by_type[control].get(clock, {})
            for f1, r1 in sorted(left.items()):
                if f1 in used:
                    continue
                pair = next(((f2, r2) for f2, r2 in sorted(right.items())
                             if f1 != f2 and f2 not in used), None)
                if pair:
                    f2, r2 = pair
                    used.update((f1, f2))
                    diffs.append(float(r1[field]) - float(r2[field]))
        cross.append(dict(positive=positive, control=control, measure=field, pairs=len(diffs),
                          up=sum(v > 1e-9 for v in diffs), tie=sum(abs(v) <= 1e-9 for v in diffs),
                          down=sum(v < -1e-9 for v in diffs)))
    return {"families_with_passage": {s: len(a) for s, a in sorted(totals.items())},
            "within_chart_pairs_one_per_family": results, "cross_family_same_clock": cross}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()
    private = args.private.resolve()
    eligible, _ = boundary(private / "radarlearn-20261204/data")
    roots = [private / r for r in ("tabletransfer/charts", "identifiability-sources/charts",
                                   "identifiability-sources/external")]
    files = []
    for chart in sorted(eligible):
        path = next(p for root in roots if (p := root / (chart + ".bms")).is_file())
        if hashlib.md5(path.read_bytes()).hexdigest() != chart:
            raise ValueError(f"MD5 불일치 {chart}")
        files.append(str(path))
    out = private / "jackroles-20261204/matched"
    out.mkdir(parents=True, exist_ok=True)
    raw = out / "passages.tsv"
    with raw.with_suffix(".partial").open("w") as target:
        subprocess.run([args.binary.resolve()], input="\n".join(files) + "\n",
                       text=True, stdout=target, check=True)
    raw.with_suffix(".partial").replace(raw)
    with raw.open() as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    result = compare(rows, eligible)
    result.update(charts=len(eligible), families=len({v["family"] for v in eligible.values()}),
                  passage_rows=len(rows), passages_sha256=hashlib.sha256(raw.read_bytes()).hexdigest())
    (out / "summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
