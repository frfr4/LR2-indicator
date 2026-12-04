"""실제 측정기 --range로 이전에 지목한 일곱 구절의 성분을 재생한다."""
import argparse
from bisect import bisect_left, bisect_right
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import subprocess
import tempfile

from audit import prior, lanes

HERE = Path(__file__).resolve().parent
# 채보 시각을 소수 여섯 자리로 기록했다. 경계만 ±1마이크로초 허용해 원시 행을 고른다.
RANGES = [(18, 89.594595, 98.378378), (22, 81.964286, 82.346939), (22, 40.408163, 40.943878),
          (23, 18.4, 19.4), (23, 25.4, 27.2), (23, 113.6, 115.6), (25, 80.0, 80.333333)]


def measure(binary, mode, chart, start, end):
    text = subprocess.check_output([binary.resolve(), mode, str(start), str(end), "1", chart], text=True)
    row = next(csv.DictReader(io.StringIO(text), delimiter="\t"))
    if row.pop("md5") != chart.stem:
        raise ValueError("원본 지문 불일치")
    heads = row.pop("key_heads", None)
    result = dict(counts={k: int(v) for k, v in row.items() if k.endswith("_events")},
                  costs={k: float(v) for k, v in row.items() if not k.endswith("_events")})
    if heads is not None:
        result["key_heads"] = int(heads)
    return result


def original_events(binary, chart, start, end, times):
    text = subprocess.check_output([binary.resolve(), "--events-range", str(start), str(end), "1", chart], text=True)
    events = []
    for row in csv.DictReader(io.StringIO(text), delimiter="\t"):
        if row["md5"] != chart.stem:
            raise ValueError("사건의 원본 지문 불일치")
        hits = [int(index) for index in row["hit_rows"].split(",")]
        # 두 추출기의 원본 행 번호와 시계를 대조하고 채보 사이트의 초 단위로 돌려준다.
        elapsed = [float(value) for value in row["hit_times_s"].split(",")]
        if any(abs(times[i - 1] - times[0] - t) > 1e-6 for i, t in zip(hits, elapsed, strict=True)):
            raise ValueError("원본 건반행과 사건 시각 불일치")
        events.append(dict(role=row["event"], from_lanes=row["from_lanes"], to_lanes=row["to_lanes"],
                           common_lanes=row["common_lanes"], hit_rows=hits,
                           bms_times_s=[times[i - 1] for i in hits], starts_before_range=bool(int(row["starts_before_span"]))))
    return events


def inspect(private, binary, chart, lo, hi, context=False, events=False):
    times, masks, _ = prior.frames(private / "identifiability-events/extract", chart)
    if not math.isfinite(lo) or not math.isfinite(hi) or hi < lo:
        raise ValueError("원본 초 단위 구간의 시작·끝을 확인하세요")
    left, right = bisect_left(times, lo - 1e-6), bisect_right(times, hi + 1e-6)
    if right <= left:
        raise ValueError("지정 구간에 판정 건반행이 없음")
    start = max(0., math.nextafter(times[left] - times[0], -math.inf))
    end = math.nextafter(times[right - 1] - times[0], math.inf)
    cropped = measure(binary, "--range", chart, start, end)
    # 전체 곡의 원래 체인을 먼저 읽어 구간 경계에서 가짜 2·3타를 만들지 않는다.
    chains, _, _ = prior.chains(private / "jackruns-20261204/extract-final", chart, times, masks)
    _, found = prior.projected_short(chains, times, masks)
    projections = []
    for blocks, other_rows, _ in found:
        first, last = blocks[0][1][0], blocks[-1][1][-1]
        if other_rows and left <= first and last < right:
            projections.append(dict(blocks=[str(lane) * len(indices) for lane, indices in blocks],
                                    other_rows=other_rows, timeline_s=[times[first], times[last]]))
    result = dict(timeline_s=[times[left], times[right-1]], rows=right-left,
                  first_grips=[lanes(m) for m in masks[left:min(left+6, right)]],
                  **cropped, projected_handoffs_with_accompaniment=projections)
    if context or events:
        result["original_context"] = measure(binary, "--context-range", chart, start, end)
    if events:
        result["events"] = original_events(binary, chart, start, end, times)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--chart", type=Path, help="실제 7키 BMS 파일")
    parser.add_argument("--range", nargs=2, type=float, metavar=("START", "END"), help="BMS 원래 시각(초), 양끝 포함")
    parser.add_argument("--context", action="store_true", help="전곡에서 분류해 구간 안에서 끝난 동작도 함께 출력")
    parser.add_argument("--events", action="store_true", help="전곡 기준 사건별 원래 레인과 BMS 타건 시각도 출력")
    args = parser.parse_args()
    if (args.chart is None) != (args.range is None):
        parser.error("--chart와 --range를 함께 지정해야 합니다")
    if args.chart is not None:
        # 카탈로그와 같은 #RANDOM 시드를 원래 파일 이름에 관계없이 사용한다.
        source = args.chart.resolve(strict=True)
        md5 = hashlib.md5(source.read_bytes()).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            chart = Path(tmp) / (md5 + ".bms")
            chart.symlink_to(source)
            result = inspect(args.private, args.binary, chart, *args.range, context=args.context, events=args.events)
    else:
        cases = json.loads((HERE / "cases.json").read_text())["charts"]
        result = []
        for number, lo, hi in RANGES:
            chart = prior.chart_path(args.private, cases[str(number)]["md5"])
            result.append(dict(number=number, **inspect(args.private, args.binary, chart, lo, hi, context=args.context, events=args.events)))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
