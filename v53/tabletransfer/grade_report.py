"""26개 등급을 현재 등재, 발행자별 난도와 실제 BMS에서 계산한 v53S로 비교한다."""
import argparse
import csv
import hashlib
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

from crosswalk import records

DIGESTS = {"easy": "35666303784977114ed3c36d9f0119b3ae5c358d47fe76a3e0077631fee79cef",
           "hard": "c06ac49f17d806bc8bc31448eafc6953c996a9fbd8bd67002566d8532da036b3"}


def bins(root, lamp, fetch):
    file = root/"komasan"/(lamp+".json")
    if fetch and not file.exists():
        url = "https://komasan.xyz/bms-tool/tables/body/"+lamp+".json"
        with urlopen(Request(url, headers={"User-Agent":"Mozilla/5.0"}), timeout=30) as res:
            body = res.read()
        if hashlib.sha256(body).hexdigest() != DIGESTS[lamp]:
            raise ValueError("Komasan 발행판이 바뀌었습니다")
        file.parent.mkdir(exist_ok=True, parents=True)
        with file.open("xb") as f:
            f.write(body)
    if hashlib.sha256(file.read_bytes()).hexdigest() != DIGESTS[lamp]:
        raise ValueError(f"검증한 Komasan {lamp} 원본과 다릅니다")
    out = {}
    for k, interval in records(file).items():
        lo, hi = interval.split("...")
        out[k] = (float(lo) if lo else -math.inf, float(hi) if hi else math.inf)
        if not out[k][0] < out[k][1]:
            raise ValueError(interval)
    return out


def historic(root, lamp):
    files = [root/"topcheck"/f"walkure2020-{table}.csv" for table in
             ("insane","overjoy","second","satellite","stella")]
    lookup = defaultdict(set)
    for file in files:
        with file.open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                md5, = parse_qs(urlparse(row["URL"]).query)["bmsmd5"]
                if not re.fullmatch("[0-9a-f]{32}",md5):
                    raise ValueError(md5)
                num = re.fullmatch(r"(-?)★([0-9]+(?:\.[0-9]+)?)", row[lamp.upper()].strip())
                if num:
                    lookup[md5].add(float(num[1]+num[2]))
    return {md: next(iter(v)) for md,v in lookup.items() if len(v)==1}


def median(values):
    if not values:
        return None
    v = sorted(values)
    i = len(v)//2
    return v[i] if len(v)%2 else (v[i-1]+v[i])/2


def fmt(v):
    return "—" if v is None else f"{(0. if v==0. else v):.2f}"


def state(coverage, value):
    return f"{fmt(value)} ({coverage})" if coverage else "—"


def make(root, out, fetch):
    tiers = {t: records(root/"tables"/(t+".json")) for t in ("satellite","stella")}
    old = {lamp: historic(root, lamp) for lamp in DIGESTS}
    proxy = {lamp: bins(root, lamp, fetch) for lamp in DIGESTS}
    with (root/"native.tsv").open() as f:
        raw = {r["md5"]: (float(r["s_easy"]) if int(float(r["gauge_easy_available"])) else None,
                          float(r["s_hard"])) for r in csv.DictReader(f,delimiter="\t")}
    with (out/"crosswalk.tsv").open() as f:
        cross = {(r["table"],int(r["grade"]),r["reference"]): r for r in csv.DictReader(f,delimiter="\t")}
    lines = [
        "# 새틀라이트·스텔라 전 등급의 대응과 EASY 중앙값",
        "",
        "공식 안내는 표를 처음 만들었을 때의 대응 범위를 설명하며, 현재와 상당한 차이가 날 수 있다고 명시한다. 현재 동일 차분 등재는 MD5 기준이다. ★는 제1발광, ★★는 제3기 오버조이, ☆는 통상 난이도다. [STELLAVERSE 공식 안내](https://stellabms.xyz/introduce) · [등급별 교집합 수와 분위수](results/crosswalk.tsv)",
        "",
        "공개 별값 열은 발행 시점과 모형이 다르다. 2020년 열은 Walkure 저자가 다섯 표를 합쳐 시험한 당시 추정점의 중앙값이다. Komasan 열은 2026년 5월 자료에서 발행자가 EASY 표에 실제로 수록한 구간을 썼다. 각 곡의 하단·상단에서 따로 중앙값을 구해 가능한 범위를 표시했다. 우측의 S는 원본을 실제 게임 계산식으로 읽은 결과다. 괄호는 해당 출처에서 별값이나 구간을 확인한 해당 등급의 차분 수다. S의 EASY 사용 불가 차분은 EASY 중앙값에서 제외했다. [2020년 공개 추정표](https://docs.google.com/spreadsheets/d/1mBHmEuikMSrOsThVsTOmp0DxSuCudXvFpL1EhuXaGfI/edit) · [Komasan 산정 및 불확실성 표시](https://komasan.xyz/bms-tool/estimate/) · [게이지별 전체 숫자](results/grade-lamps.tsv)",
        "",
        "| 등급 | 설립 당시 대응 | 발광 / OJ 중복 수 | 2020 EASY | Komasan EASY | 원본 S EASY |",
        "|---|---|---:|---:|---:|---:|",
    ]
    with (out/"grade-lamps.tsv").open("w",encoding="utf8",newline="") as f:
        w = csv.writer(f,delimiter="\t",lineterminator="\n")
        w.writerow(["table","level","lamp","listed","native_n","S_median","2020_n","2020_median",
                    "Komasan_n","Komasan_median_lower","Komasan_median_upper","S_minus_2020_paired_n",
                    "S_minus_2020_paired_median","S_le25.5","2020_le25.5"])
        for name, grades in tiers.items():
            for g in range(13):
                keys = {k for k,v in grades.items() if v==str(g)}
                for col, lamp in enumerate(DIGESTS):
                    s = [raw[k][col] for k in keys&raw.keys() if raw[k][col] is not None]
                    then = [old[lamp][k] for k in keys&old[lamp].keys()]
                    bounds = [proxy[lamp][k] for k in keys&proxy[lamp].keys()]
                    paired = [raw[k][col]-old[lamp][k] for k in keys&old[lamp].keys()&raw.keys() if raw[k][col] is not None]
                    lo = median([a for a,b in bounds])
                    hi = median([b for a,b in bounds])
                    w.writerow([name,g,lamp,len(keys),len(s),fmt(median(s)),len(then),fmt(median(then)),
                                len(bounds),fmt(lo),fmt(hi),len(paired),fmt(median(paired)),
                                sum(v<=25.5 for v in s),sum(v<=25.5 for v in then)])
                    if lamp == "easy":
                        a,b = (cross[name,g,k] for k in ("insane","overjoy"))
                        level = ("sl" if name=="satellite" else "st")+str(g)
                        weak = f"{fmt(lo)}~{fmt(hi)} ({len(bounds)})" if bounds else "—"
                        lines.append(f"| {level} | {a['founding_guide']} | {a['matched']} / {b['matched']} | "
                                     f"{state(len(then),median(then))} | {weak} | {state(len(s),median(s))} |")
    lines += ["","등급마다 각 자료에 남은 차분이 달라 중앙값끼리 뺀 값으로 모델 오차를 계산할 수 없다. TSV의 paired 열은 두 수치가 모두 있는 동일 MD5만 비교한다. 현재 목표인 Walkure EASY·HARD와 실제 BEST를 사용한 개발군 집계는 별도로 보존했다. [Walkure·BEST 대조](cohorts.md) · [최상위 차분 대조](topcheck.md)"]
    lines += ["", "## 대응표와 실제 S의 차이", "",
              "등급별로 대응 발광·오버조이 구간의 원곡에서 같은 S를 실행했다. 같은 원곡은 두 쪽에 넣지 않고, 한 원곡의 여러 차분은 먼저 중앙값으로 합쳤다. 공식 안내의 상·중·하 세분은 비교표 차분에 없어서 해당 정수 단계 전체를 사용했다. sl5와 ★8~9의 S EASY 중앙값은 6.10 대 8.11, sl12와 ★18~19는 16.19 대 18.33, st11과 ★★7은 26.09 대 26.69였다. st12와 ★★7은 26.70 대 26.69였다.", "",
              "예전 대응 기준과 현재 선곡 구성만으로 차이가 생기는지 한 번 더 검사했다. 발행자가 같고 2020년 EASY가 0.20 이내인 다른 원곡을 비교해, 양쪽에서 S가 2020년 값을 얼마나 벗어나는지 구했다. sl9·10·11·12에서 새틀라이트 쪽이 각각 1.52·1.25·1.47·1.45 더 낮았다. 각각 50·46·61·68차분이 대응했다. st7~9에서 같은 차이는 0.04·0.08·0.23이었다. 이 비교는 과거 공개 추정치가 있는 부분에서 확인한 난도표 간 차이다. st11·12의 최상단에서는 이런 조건에 맞는 오버조이 차분이 한 개뿐이었다. [대조 원곡 수와 전 구간 차이](results/peer-bands.tsv)"]
    (out.parent/"등급별환산.md").write_text("\n".join(lines)+"\n",encoding="utf8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("private", type=Path)
    p.add_argument("results", type=Path)
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    make(args.private,args.results,args.fetch)
