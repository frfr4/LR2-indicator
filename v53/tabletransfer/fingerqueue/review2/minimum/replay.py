"""동결한 네 마디의 실제 시각과 판정 수를 확인하고, 기존 S의 HARD 시나리오를 재생한다."""
import argparse
import csv
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import subprocess
from statistics import median


def replay(private, exe):
    root = private / "passage-blind-20261204"
    frozen = (root / "frozen.json").read_bytes()
    if hashlib.sha256(frozen).hexdigest() != "dc92a843850805e0f6afc1651f4b5ef9e869f195f748c2f0e64be7290f72c9a8":
        raise ValueError("사전 제시 자료 지문 불일치")
    for pair in json.loads(frozen)["pairs"]:
        chart = private / "identifiability-sources/charts" / (pair["md5"] + ".bms")
        data = chart.read_bytes()
        if hashlib.md5(data).hexdigest() != pair["md5"] or hashlib.sha256(data).hexdigest() != pair["source_sha256"]:
            raise ValueError("원본 지문 불일치")
        intervals = pair["regions"]
        bounds = [str(intervals[tag][edge]) for tag in ("A", "B") for edge in ("sec", "end")]
        output = subprocess.check_output([exe, chart, *bounds], text=True)
        rows = list(csv.DictReader(io.StringIO(output), delimiter="\t"))
        if [(int(r["phase"]),r["region"]) for r in rows] != [(p,t) for p in range(67) for t in ("A","B")]:
            raise ValueError("위상/구간 불일치")
        for row in rows:
            region = intervals[row["region"]]
            if int(row["heads"]) != region["heads"] + region["scratch"]:
                raise ValueError("사전 동결한 판정 수 불일치")
        print(pair["official_title"])
        # 0~2는 기존 S 위상, 3~66은 같은 능력에서 오차 위치만 바꾼 사후 민감도 대조다.
        print("\t".join(rows[0]))
        for row in rows[:6]:
            print("\t".join(row.values()))
        extra = rows[6:]
        lows_a = [float(row["minimum"]) for row in extra[::2]]
        lows_b = [float(row["minimum"]) for row in extra[1::2]]
        directions = Counter("동률" if abs(a-b)<1e-8 else "A" if a<b else "B"
                             for a,b in zip(lows_a,lows_b,strict=True))
        print("추가 64위상", {k:directions[k] for k in ("A","B","동률")},
              "최저 중앙값", median(lows_a), median(lows_b))


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("private", type=Path)
    arg.add_argument("exe", type=Path)
    args = arg.parse_args()
    replay(args.private.resolve(), args.exe.resolve())
