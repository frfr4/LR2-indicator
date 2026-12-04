"""고정 Walkure 공개 차분 중 기존 S 카탈로그 밖에 있는 차분 수를 확인한다."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("entries", type=Path, help="고정 스냅샷의 entries.json")
    args = parser.parse_args()
    entries = args.entries.read_bytes()
    catalog = Path(__file__).resolve().parents[1] / "fingering/results/charts-v53s.tsv.gz"
    charts = gzip.decompress(catalog.read_bytes())
    if hashlib.sha256(entries).hexdigest() != "d351121265bb0f726811b85f6c0054cc9199f15de625436648a61a95f943fbb7":
        raise ValueError("Walkure 스냅샷 SHA-256이 다릅니다.")
    if hashlib.sha256(charts).hexdigest() != "0113e016ca6c3264774e7d9bdb8d0f6fa67d4f7f833ebdeaad1e7ac13a49e18b":
        raise ValueError("S 카탈로그 SHA-256이 다릅니다.")
    old = {line.split()[0].decode("ascii") for line in charts.splitlines()}
    records = json.loads(entries)
    typed = Counter(r["entryType"] for r in records)
    rated = {r["md5"]: r["clearDifficultyStarRatings"] for r in records if r["entryType"] == "chart"}
    if len(old) != 6238 or typed != {"chart": 1252, "course": 12} or len(rated) != typed["chart"]:
        raise ValueError("카탈로그 또는 Walkure 항목 수가 예상과 다릅니다.")
    available = Counter((r["easy"] is not None, r["hard"] is not None) for r in rated.values())
    print(f"기존 카탈로그 {len(old)}, Walkure 차분 {len(rated)}, 코스 {typed['course']}")
    print(f"양쪽 난도 {available[True, True]}, EASY만 {available[True, False]}, "
          f"HARD만 {available[False, True]}, 둘 다 없음 {available[False, False]}")
    print(f"기존 MD5 일치 {len(old & rated.keys())}, 카탈로그 밖 차분 {len(rated.keys() - old)}")


if __name__ == "__main__":
    main()
