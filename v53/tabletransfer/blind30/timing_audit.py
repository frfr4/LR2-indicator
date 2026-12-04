"""SP7의 단일 #BPM, 양수 BPM 토큰 및 STOP을 원본에서 독립 적분해 C++ 출력과 대조한다.

사용법: python -S timing_audit.py private/native.tsv private/MD5.bms ... > private/summary.json
native.tsv는 같은 차분 경로를 넘긴 timing_audit.cpp의 표준 출력이다.
"""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import groupby
from math import isclose
from pathlib import Path

EPS = 1e-8
FIELDS = "first last frame_count main peak sustained upper equivalent_seconds exposure dose energy before_balance human_peak human_work raw final".split()


def raw_timing(data):
    bars, bpms, stops, rows = {}, {}, {}, defaultdict(dict)
    count = Counter()
    header_bpm = None
    last_bar = 0
    for line in data.decode("latin1").upper().splitlines():
        line = line.strip()
        if re.match(r"#(?:RANDOM|SETRANDOM|IF\s|BASE\s|SWITCH|SETSWITCH)", line):
            raise ValueError("독립 검산이 지원하지 않는 조건 분기 또는 토큰 표기")
        head = re.fullmatch(r"#(BPM|BPM\w\w|STOP\w\w)\s+(\S+)", line)
        if head:
            tag, value = head.groups()
            if tag == "BPM":
                header_bpm = Fraction(value)
            elif tag.startswith("BPM"):
                bpms[tag[-2:]] = Fraction(value)
            else:
                stops[tag[-2:]] = Fraction(value)
        row = re.fullmatch(r"#(\d{3})(\w\w):\s*(\S+)", line)
        if not row:
            continue
        measure, channel, content = row.groups()
        measure = int(measure)
        last_bar = max(last_bar, measure)
        if channel == "02":
            bars[measure] = Fraction(content)
        if channel not in {"03", "08", "09", "SC"}:
            continue
        if len(content) % 2:
            raise ValueError("잘린 BMS 토큰")
        for i in range(0, len(content), 2):
            token = content[i:i+2]
            if token == "00":
                continue
            if channel == "SC":
                raise ValueError("SCROLL이 있는 차분은 별도 독립 검산 필요")
            count[channel] += 1
            position = (measure, Fraction(i, len(content)))
            if channel in rows[position]:
                raise ValueError("중첩 BPM/STOP 채널")
            rows[position][channel] = token
    if header_bpm is None or header_bpm <= 0:
        raise ValueError("초기 BPM 없음")
    for measure in range(last_bar + 2):
        rows[measure, Fraction(0)]
    elapsed = previous = Fraction(0)
    current = header_bpm
    tempo = [(0., float(current), 0)]
    pauses, starts = [], []
    start_beat = Fraction(0)
    for (measure, fraction), tokens in sorted(rows.items()):
        if fraction == 0 and measure:
            start_beat += 4 * bars.get(measure - 1, 1)
        beat = start_beat + 4 * bars.get(measure, 1) * fraction
        elapsed += (beat - previous) * 60 / current
        if fraction == 0:
            starts.append(float(elapsed))
        next_bpm = current
        if "03" in tokens:
            next_bpm = Fraction(int(tokens["03"], 16))
        if "08" in tokens:
            next_bpm = bpms[tokens["08"]]
        if next_bpm <= 0:
            raise ValueError("음수/영 BPM은 이 검산의 범위 밖")
        if current != next_bpm:
            tempo.append((float(elapsed), float(next_bpm), measure))
        current = next_bpm
        if "09" in tokens:
            pause = stops[tokens["09"]] * 60 / (48 * current)
            if pause:
                pauses.append((float(elapsed), float(pause)))
                elapsed += pause
        previous = beat
    return tempo, pauses, starts, bars, count


def compare(actual, expected):
    if len(actual) != len(expected) or not all(
        len(left) == len(right) and all(isclose(a, b, rel_tol=0, abs_tol=EPS) for a, b in zip(left, right))
        for left, right in zip(actual, expected)
    ):
        raise ValueError("BMS 원본 시간 적분과 S 디코더 결과 불일치")


def summarize(path, native):
    data = path.read_bytes()
    if hashlib.md5(data).hexdigest() != path.stem:
        raise ValueError("원본 MD5 불일치")
    tempos, pauses, starts, bars, count = raw_timing(data)
    compare(native["tempo"], [row[:2] for row in tempos])
    # S Change의 STOP 시각은 정지 종료 시각이다.
    compare([(t - p, p) for t, _, p, _ in native["change"] if p], pauses)
    metric_row, = native["metrics"]
    metrics = dict(zip(FIELDS, metric_row, strict=True))
    frames = native["frame"]
    last = metrics["last"]

    def segment(begin, end):
        rows = [n for t, n, *_ in frames if begin-EPS <= t < end-EPS]
        return {"rows": len(rows), "heads": int(sum(rows))}

    sections = []
    for i, (t, bpm, measure) in enumerate(tempos):
        end = tempos[i + 1][0] if i + 1 < len(tempos) else last + 2*EPS
        sections.append({"measure": measure, "start_s": t, "bpm": bpm,
                         "duration_through_last_s": (min(last, end) - t if min(last, end) - t > EPS else 0.), **segment(t, end)})
    bar_runs = []
    for scale, group in groupby(range(len(starts) - 1), key=lambda m: bars.get(m, 1)):
        members = list(group)
        first, end = members[0], members[-1] + 1
        if scale != 1:
            bar_runs.append({"first": first, "end_exclusive": end, "scale": str(scale),
                             "start_s": starts[first], "end_s": starts[end], **segment(starts[first], starts[end])})
    return {"source_sha256": hashlib.sha256(data).hexdigest(), "native": metrics,
            "raw_token_counts": count, "tempo_sections": sections,
            "stops_start_duration_s": pauses, "measure_length_declarations": len(bars),
            "nonstandard_before_last_frame_by_ratio": dict(Counter(
                str(v) for m, v in bars.items() if v != 1 and starts[m] < last-EPS)),
            "nonstandard_measure_runs": bar_runs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control-pair", nargs=2, metavar=("SOURCE_MD5", "UNIFORM_MD5"),
                        help="같은 박·타건을 보존한 원본과 4/4 대조본의 native 출력 비교")
    parser.add_argument("native", type=Path)
    parser.add_argument("bms", nargs="+", type=Path)
    args = parser.parse_args()
    native = defaultdict(lambda: defaultdict(list))
    with args.native.open() as f:
        for key, kind, *values in csv.reader(f, delimiter="\t"):
            native[key][kind].append(list(map(float, values)))
    results = {path.stem: summarize(path, native[path.stem]) for path in args.bms}
    if args.control_pair:
        a, b = args.control_pair
        if any(key not in results for key in (a, b)):
            raise ValueError("비교 대상 BMS 파일 누락")
        for kind in ("tempo", "change", "frame", "metrics"):
            compare(native[a][kind], native[b][kind])
        pairs = list(zip(native[a]["frame"], native[b]["frame"], strict=True))
        results["four_beat_measure_control"] = {
            "source": a, "uniform": b,
            "unchanged": ["frame_time", "key_mask", "scratch", "tempo", "stop", "reading_metrics"],
            "absolute_tolerance": EPS,
            "max_frame_time_difference": max(abs(x[0]-y[0]) for x, y in pairs),
            "max_mask_difference": max(abs(x[2]-y[2]) for x, y in pairs),
            "raw_axis": [results[key]["native"]["raw"] for key in (a, b)],
        }
    print(json.dumps(results, indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
