"""공개된 v53U 집계표로 기록 수 구성과 보조 난도 표본 크기의 영향을 재계산한다."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from statistics import fmean


HERE = Path(__file__).resolve().parent
INPUTS = HERE.parents[1] / "generalize" / "results"
BANDS = ("1-499", "500-1499", "1500+")
GROUPS = ("rated", "unrated")


def read(name):
    with (INPUTS / name).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source, delimiter="\t"))


def composition():
    rows = read("support.tsv")
    by_key = {(r["lamp"], r["group"], r["records_per_chart"]): r for r in rows}
    expected = {(lamp, group, band) for lamp in ("easy", "hard")
                for group in GROUPS for band in ("all", *BANDS)}
    if len(rows) != len(by_key) or by_key.keys() != expected:
        raise ValueError("기록 수 구간 또는 게이지 집계가 중복되거나 누락되었습니다.")
    results = {}
    for lamp in ("easy", "hard"):
        band_rows = {g: [by_key[lamp, g, b] for b in BANDS] for g in GROUPS}
        if len({r["slope"] for r in rows if r["lamp"] == lamp}) != 1:
            raise ValueError("두 집단의 통과 확률 식별력 계수가 다릅니다.")
        cells = {}
        standardized = {}
        for group in GROUPS:
            total = by_key[lamp, group, "all"]
            cells[group] = []
            for r in band_rows[group]:
                n = int(r["records"])
                cells[group].append(dict(charts=int(r["charts"]), records=n,
                                         record_share=round(n / int(total["records"]), 7)))
            for col in ("records", "charts"):
                if sum(cell[col] for cell in cells[group]) != int(total[col]):
                    raise ValueError(f"{lamp} {group} {col} 합계가 일치하지 않습니다.")
            counts = [cell["records"] for cell in cells[group]]
            denominator = sum(counts)
            standardized[group] = {}
            for measured in GROUPS:
                values = {}
                for model in ("S", "U"):
                    col = f"{model}_brier"
                    value = sum(n * float(r[col]) for n, r in zip(counts, band_rows[measured])) / denominator
                    if measured == group and abs(value - float(total[col])) > 1.01e-7:
                        raise ValueError(f"{group} {col} 구간 합산값이 공개 전체 오차와 다릅니다.")
                    values[model] = value
                standardized[group][measured] = round(values["U"] - values["S"], 7)
        results[lamp] = dict(cells=cells, delta_brier_by_target_weights=standardized)
    return results


def paired_masking():
    rows = read("proxy_check.tsv")
    by_key = {(int(r["draw"]), r["target"]): r for r in rows}
    targets = ("easy", "hard", "gap")
    draws = range(1, 11)
    if len(rows) != len(by_key) or by_key.keys() != {(i, t) for i in draws for t in targets}:
        raise ValueError("정답 가림 검사의 10회 추출 또는 측정 항목이 누락·중복되었습니다.")
    paired = []
    for i in draws:
        counts = {(int(by_key[i, t]["eligible"]), int(by_key[i, t]["paired"])) for t in targets}
        if len(counts) != 1:
            raise ValueError("동일 추출 내 게이지별 차분 수가 다릅니다.")
        eligible, count = counts.pop()
        if eligible != 255 or not 0 < count <= eligible:
            raise ValueError("정답 가림 검사의 적격·공통 차분 수가 예상 범위를 벗어났습니다.")
        paired.append(count)
    means = {}
    for target in targets:
        means[target] = {
            col: round(fmean(float(by_key[i, target][col]) for i in draws), 7)
            for col in ("full_bias", "sample200_bias", "full_mae", "sample200_mae")
        }
    return dict(paired_charts_per_draw=paired, draw_means=means)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="보관한 보고서와 바이트 단위로 비교")
    args = parser.parse_args()
    result = dict(
        input_sha256={name: hashlib.sha256((INPUTS / name).read_bytes()).hexdigest()
                      for name in ("support.tsv", "proxy_check.tsv")},
        records_per_chart_bands=BANDS, support=composition(), masked_proxy=paired_masking(),
    )
    data = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if data.encode("utf-8") != (HERE / "report.json").read_bytes():
            raise SystemExit("보관한 report.json과 재계산 결과가 다릅니다.")
        print("기록 수 구성과 정답 가림 집계가 report.json과 일치합니다.")
    else:
        print(data, end="")


if __name__ == "__main__":
    main()
