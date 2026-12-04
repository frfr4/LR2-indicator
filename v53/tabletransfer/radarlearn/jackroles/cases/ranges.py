"""실제 측정기 --range로 이전에 지목한 일곱 구절의 성분을 재생한다."""
import argparse
from bisect import bisect_left, bisect_right
import csv
import io
import json
import math
from pathlib import Path
import subprocess

from audit import prior, lanes

HERE = Path(__file__).resolve().parent
# 채보 시각을 소수 여섯 자리로 기록했다. 경계만 ±1마이크로초 허용해 원시 행을 고른다.
RANGES = [(18, 89.594595, 98.378378), (22, 81.964286, 82.346939), (22, 40.408163, 40.943878),
          (23, 18.4, 19.4), (23, 25.4, 27.2), (23, 113.6, 115.6), (25, 80.0, 80.333333)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()
    cases = json.loads((HERE / "cases.json").read_text())["charts"]
    results = []
    for number, lo, hi in RANGES:
        chart = prior.chart_path(args.private, cases[str(number)]["md5"])
        times, masks, _ = prior.frames(args.private / "identifiability-events/extract", chart)
        left, right = bisect_left(times, lo - 1e-6), bisect_right(times, hi + 1e-6)
        if right <= left:
            raise ValueError("지정 구간에 판정 건반행이 없음")
        start = max(0., math.nextafter(times[left] - times[0], -math.inf))
        end = math.nextafter(times[right - 1] - times[0], math.inf)
        text = subprocess.check_output([args.binary.resolve(), "--range", str(start), str(end), "1", chart], text=True)
        row = next(csv.DictReader(io.StringIO(text), delimiter="\t"))
        if row.pop("md5") != chart.stem:
            raise ValueError("원본 지문 불일치")
        results.append(dict(number=number, timeline_s=[times[left], times[right-1]], rows=right-left,
                            first_grips=[lanes(m) for m in masks[left:min(left+6, right)]],
                            counts={k:int(v) for k,v in row.items() if k.endswith("_events")},
                            costs={k:float(v) for k,v in row.items() if not k.endswith("_events")}))
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
