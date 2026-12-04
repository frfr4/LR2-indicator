"""학습곡선의 시드별 폭과 큰 오차 사례 주변의 학습 차분을 비교한다."""
import argparse
import csv
import os
from pathlib import Path

from run import MODEL, LAMPS, np, digest, design, read_development, write_tsv


def read(directory, name):
    with (directory / name).open(encoding="utf-8") as source:
        return list(csv.DictReader(source, delimiter="\t"))


def summary(curve):
    result = []
    for frac in (8, 4, 2, 1):
        for part in ("train", "validation"):
            for g in LAMPS:
                rows = [r for r in curve if (r["denominator"], r["population"], r["lamp"]) ==
                        (str(frac), part, g)]
                row = dict(denominator=frac, population=part, lamp=g, seeds=len(rows))
                for col in ("mae", "strict"):
                    if rows[0][col] == "":
                        continue
                    values = [float(r[col]) for r in rows]
                    for name, agg in (("mean", np.mean), ("median", np.median), ("min", min), ("max", max)):
                        row[col+"_"+name] = round(float(agg(values)), 5)
                if g == "gap":
                    for stat in ("mean", "median", "min", "max"):
                        row["strict_"+stat] = ""
                result.append(row)
    return result


def neighbours(d, out):
    cases = read(out, "worst.tsv")
    with np.load("s_inputs.npz", allow_pickle=False) as inp:
        dev = inp["dev"]
        title = inp["titles"][dev]
        features = inp["L"][dev]
    results = []
    for j, g in enumerate(LAMPS[:2]):
        z, weight = design(d, j, MODEL)
        for case in (c for c in cases if c["lamp"] == g):
            idx, = np.flatnonzero(d["md"] == case["md5"])
            ids = np.flatnonzero((d["fold"] != d["fold"][idx]) & np.isfinite(d["Y"][:, j]))
            sd = z[ids].std(axis=0)
            scale = weight / np.where(sd > 1e-8, sd, 1.)
            distance = np.linalg.norm((z[ids] - z[idx]) * scale, axis=1)
            pos = np.argmin(distance)
            other = ids[pos]
            if round(float(distance[pos]), 6) != float(case["nearest"]):
                raise ValueError("전체 S 손동작 모델에서 측정한 이웃 거리 불일치")
            row = dict(lamp=g, prediction=case["prediction"], distance=case["nearest"])
            for who, key in (("chart", idx), ("neighbor", other)):
                row[who+"_md5"] = d["md"][key]
                row[who+"_title"] = title[key]
                row[who+"_reference"] = float(d["Y"][key,j])
                row[who+"_notes"] = int(features[key, 30])
                row[who+"_total_header"] = float(features[key, 34])
                row[who+"_poor_damage"] = float(features[key, 36])
            results.append(row)
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("prepared", type=Path)
    ap.add_argument("results", type=Path)
    args = ap.parse_args()
    out = args.results.resolve()
    os.chdir(args.prepared)
    import json
    manifest = json.loads((out / "manifest.json").read_text())
    if digest(Path("s_inputs.npz")) != manifest["inputs"]["s_inputs.npz"]:
        raise ValueError("학습곡선 생성에 사용된 S 입력 해시와 다릅니다.")
    write_tsv(out, "seed_range.tsv", summary(read(out, "curve.tsv")))
    write_tsv(out, "neighbors.tsv", neighbours(read_development(), out))


if __name__ == "__main__":
    main()
