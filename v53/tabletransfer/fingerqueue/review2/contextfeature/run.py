"""기존 jackroles 원본에서 라벨 없이 고정한 재타 특징 두 개를 전수 추출한다."""
import argparse
import csv
import hashlib
import importlib.util
import io
import json
import math
import os
import statistics
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
RADAR = HERE.parents[2] / "radarlearn"


def module(name, script):
    spec = importlib.util.spec_from_file_location(name, script)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_text(text):
    return list(csv.DictReader(io.StringIO(text), delimiter="\t"))


def table(path, columns, rows):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        w = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore", delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    Path(stream.name).replace(path)


def controls(exe):
    def play(times, masks):
        lines = "".join(f"{t} {m}\n" for t, m in zip(times, masks, strict=True))
        row, = read_text(subprocess.check_output([exe, "--rows"], input=lines, text=True))
        return [float(row[k]) for k in ("speed", "context")]
    # 46→1367은 6번 유지, 4번 제거와 1·3·7번 추가다.
    examples = [([40, 101], 1, 4, 6), ([40, 40], 2, 0, 4), ([3, 12], 0, 4, 4),
                ([1, 5], 1, 1, 3), ([7, 1], 1, 2, 4)]
    results = []
    for masks, shared, changed, heads in examples:
        speed = 8 * math.sqrt(shared / heads)
        expected = (speed, speed * changed)
        seen = play([0., .125], masks)
        faster = play([0., .0625], masks)
        mirrored = play([0., .125], [int(f"{m:07b}"[::-1], 2) for m in masks])
        for observed, target in [(seen, expected), (faster, [2*v for v in expected]), (mirrored, expected)]:
            if not all(math.isclose(a, b, rel_tol=1e-13, abs_tol=1e-13) for a,b in zip(observed, target, strict=True)):
                raise ValueError("합성 행 검산 실패")
        results.append(dict(masks=masks, shared=shared, changed=changed, heads=heads, values=seen))
    if play([0., .125, .250], [1, 2, 1]) != [0., 0.] or play([], []) != [0., 0.]:
        raise ValueError("빈 시계 또는 사이에 건반행이 있는 복귀")
    return results


def measure(private, exe, out):
    inputs = module("run_source", RADAR / "jackruns/extract.py").input_paths(private)
    train, select, _ = module("run_split", RADAR / "jackruns/model/train.py").cohorts(private / "radarlearn-20261204/data")
    if set(train) & set(select) or (train.keys() | select.keys()) - inputs.keys():
        raise ValueError("개발·선발 범위 불일치")
    ids = sorted(inputs)
    source_set = hashlib.sha256()
    for k in ids:
        content = inputs[k].read_bytes()
        if hashlib.md5(content).hexdigest() != k:
            raise ValueError("원본 MD5 불일치")
        source_set.update(f"{k} {hashlib.sha256(content).hexdigest()}\n".encode())
    tests = controls(exe)
    def part(keys):
        lines = "".join(str(inputs[k]) + "\n" for k in keys)
        rows = read_text(subprocess.check_output([exe], input=lines, text=True))
        if [r["md5"] for r in rows] != keys:
            raise ValueError("누락·재정렬된 측정값")
        return rows
    with ThreadPoolExecutor(2) as workers:
        chunks = list(workers.map(part, (ids[:len(ids)//2], ids[len(ids)//2:])))
    rows = chunks[0] + chunks[1]
    if not all(math.isfinite(float(r[c])) and float(r[c]) >= 0 for r in rows for c in ("speed", "context")):
        raise ValueError("유한한 비음수 특징 필요")
    out.mkdir(parents=True, exist_ok=True)
    table(out / "details.tsv", list(rows[0]), rows)
    table(out / "features.tsv", ["md5", "speed", "context"], rows)
    def stats(part):
        gaps = [float(r["min_repeat_ms"]) for r in part if int(r["repeated"])]
        return dict(charts=len(part), heads=sum(int(r["heads"]) for r in part),
                    repeated=sum(int(r["repeated"]) for r in part),
                    no_repeat=sum(int(r["repeated"]) == 0 for r in part),
                    sub_ms=sum(t < 1. for t in gaps), min_repeat_ms=min(gaps),
                    speed_median=statistics.median(float(r["speed"]) for r in part),
                    context_median=statistics.median(float(r["context"]) for r in part))
    manifest = dict(train=stats([r for r in rows if r["md5"] in train]),
                    select=stats([r for r in rows if r["md5"] in select]), all=stats(rows),
                    synthetic=tests, features_sha256=digest(out / "features.tsv"),
                    details_sha256=digest(out / "details.tsv"), source_set_sha256=source_set.hexdigest(),
                    code={p.name:digest(p) for p in [exe, HERE / "measure.cpp", Path(__file__)]})
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False)+"\n")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("private", "exe", "out"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    measure(args.private, args.exe.resolve(), args.out)
