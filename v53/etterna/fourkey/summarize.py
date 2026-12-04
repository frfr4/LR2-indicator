"""4키 차분별 MinaCalc 수치와 실제 동시 타건의 그립 전환을 공개 표로 정리한다."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

from grips import inspect, read_rows


SKILLS = ["Stream", "Jumpstream", "Handstream", "Stamina", "JackSpeed", "Chordjack", "Technical"]
COUNTS = ["rows", "chord_pairs", "changed_shared", "same_grip", "disjoint", "linked_triples", "transferred"]
FIELDS = ["pack_id", "title", "artist", "difficulty", "chart_index", "sha256", "chartkey",
          "timed_rows_sha256", "Overall", *SKILLS, "cj_rank", "gap", "selected", *COUNTS,
          "example_times_s", "example_lanes"]


def row_result(chart):
    row_path = Path(chart["timed_rows_file"])
    raw = row_path.read_bytes()
    if row_path.suffix == ".gz":
        raw = gzip.decompress(raw)
    if hashlib.sha256(raw).hexdigest() != chart["timed_rows_sha256"]:
        raise ValueError(f"{chart['title']}: 시각열 지문 불일치")
    measures = inspect(read_rows(row_path))
    if int(chart["rows"]) != measures["rows"]:
        raise ValueError(f"{chart['title']}: 행 수 불일치")
    case = measures.pop("example")
    cj = float(chart["Chordjack"])
    js = float(chart["JackSpeed"])
    selected = cj >= 20 and cj - js >= 5 and js <= 0.8 * cj
    result = {k: chart[k] for k in FIELDS if k in chart}
    result.update(measures, cj_rank=1 + sum(float(chart[s]) > cj for s in SKILLS),
                  gap=f"{cj - js:.6f}", selected=int(selected),
                  example_times_s=" ".join(map(str, case["times_s"])) if case else "",
                  example_lanes=" ".join(case["lanes"]) if case else "")
    return result


def summary(rows):
    hits = [r for r in rows if int(r["selected"])]
    return {"file_charts": len(rows), "unique_chartkeys": len({r["chartkey"] for r in rows}),
            "selected": len(hits), "selected_unique_chartkeys": len({r["chartkey"] for r in hits}),
            "selected_cj_first": sum(int(r["cj_rank"]) == 1 for r in hits),
            "selected_with_example": sum(bool(r["example_lanes"]) for r in hits)}


def read_tsv(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_ratings", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = sorted((row_result(r) for r in read_tsv(args.private_ratings)),
                  key=lambda r: (int(r["pack_id"]), r["sha256"], int(r["chart_index"])))
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(summary(rows), ensure_ascii=False))


if __name__ == "__main__":
    main()
