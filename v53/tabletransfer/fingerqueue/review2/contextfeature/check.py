"""독립 sidecar 노트로 건반행을 재구성해 C++ 전곡 두 열을 대조한다."""
import argparse
from collections import defaultdict
import csv
import gzip
import json
import math
from pathlib import Path


def check(table, sidecars, ids):
    with table.open() as f:
        target = {r["md5"]: r for r in csv.DictReader(f, delimiter="\t") if r["md5"] in ids}
    if set(target) != set(ids):
        raise ValueError("누락된 전곡 특징")
    report = []
    for md in ids:
        with gzip.open(sidecars / (md + ".json.gz"), "rt") as src:
            data = json.load(src)
        times = defaultdict(set)
        for lane, t, end, beat, judged in data["notes"]:
            if judged and lane < 7:
                times[t].add(lane+1)
        ordered = sorted(times.items())
        samples, products = [], []
        examples = defaultdict(list)
        for (start, prev), (finish, cur) in zip(ordered, ordered[1:]):
            hertz = 1. / (finish-start)
            common = prev & cur
            changing = prev ^ cur
            for lane in common:
                samples.append(hertz*hertz)
                products.append((hertz*len(changing))**2)
            if common and len(changing) == 4:
                key = f"{''.join(map(str,sorted(prev)))}->{''.join(map(str,sorted(cur)))}"
                examples[key].append([start, finish])
        heads = sum(map(len, times.values()))
        measured = [math.sqrt(math.fsum(c) / heads) if heads else 0. for c in (samples, products)]
        reference = [float(target[md][col]) for col in ("speed", "context")]
        if not all(math.isclose(a, b, abs_tol=1e-12, rel_tol=1e-12) for a,b in zip(measured, reference)):
            raise ValueError("독립 머리 재생의 수치 불일치")
        report.append(dict(md5=md, heads=heads, rows=len(times), repeated=len(samples),
                           first_examples={kind:values[0] for kind,values in examples.items()},
                           speed=measured[0], context=measured[1], max_abs_error=max(abs(a-b) for a,b in zip(measured, reference))))
    return report


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("table",type=Path)
    parser.add_argument("sidecars",type=Path)
    parser.add_argument("md5",nargs="+")
    args=parser.parse_args()
    print(json.dumps(check(args.table, args.sidecars, args.md5), ensure_ascii=False, indent=2))
