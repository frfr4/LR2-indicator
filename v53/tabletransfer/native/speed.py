"""공식 네 표의 실물 BMS에서 반올림 전 순수 가속 회귀를 측정하고 재개한다."""

import argparse
import csv
import fcntl
import gzip
import hashlib
import json
import math
import os
import signal
import sqlite3
import subprocess
import tempfile
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORDERS = ("1234567", "7654321", "1357246", "6427531", "1324657", "7564231")
AXES = ("JACK", "CHORD")
CHECK_DOMAIN = b"OpenLR2-raw-speed-direct-v1/"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_batch(exe, charts, known, sample, keys):
    paths = [charts / (k + ".bms") for k in keys]
    for k, p in zip(keys, paths, strict=True):
        raw = p.read_bytes()
        if (
            hashlib.md5(raw).hexdigest() != k
            or hashlib.sha256(raw).hexdigest() != known[k]
        ):
            raise ValueError("원본 변경 " + k)
    src = "".join(
        f"{int(k in sample)}\t{p}\n" for k, p in zip(keys, paths, strict=True)
    )
    result = subprocess.run(
        [str(exe)], input=src, text=True, stdout=subprocess.PIPE, check=True
    )
    lines = result.stdout.splitlines()
    if [l.split("\t", 1)[0] for l in lines] != keys:
        raise ValueError("불완전한 속도 측정")
    return [(k, line) for k, line in zip(keys, lines, strict=True)]


def counts():
    return dict.fromkeys(("lower", "equal", "higher"), 0)


def report(db, native, inputs, checked, fingerprint):
    native_axis = {}
    disjoint_transitions = {}
    with native.open() as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r["md5"] in inputs:
                native_axis[r["md5"]] = (float(r["axis_jack"]), float(r["axis_chord"]))
                disjoint_transitions[r["md5"]] = int(r["motion_disjoint_chord_transitions"])
    assert len(native_axis) == len(inputs)
    prior_path = HERE.parent.parent / "balance/results/speed.tsv.gz"
    with gzip.open(prior_path, "rt") as f:
        prior = {
            r["md5"]: [
                float(r[f"native_{v}_{x}"]) for v in (98, 100, 102) for x in AXES
            ]
            for r in csv.DictReader(f, delimiter="\t")
        }
    prior_rows = 0
    prior_rounded_mismatches = []
    prior_max = 0.0
    by = {order: {j: counts() for j in AXES} for order in ORDERS}
    sums = {j: counts() for j in AXES}
    contrasts = ((0, 1), (2, 3), (4, 5), (0, 2), (0, 4))
    layout_comparison = {
        f"{ORDERS[left]}_{ORDERS[right]}": {
            axis: {"different_before_rounding": 0, "largest_absolute_difference": 0.0}
            for axis in AXES
        }
        for left, right in contrasts
    }
    errors = []
    low = []
    ties = []
    baseline = []
    finished = sampled = calls = reused = 0
    minimum = {j: None for j in AXES}
    for md, line in db.execute("select md,line from done order by md"):
        a = line.split("\t")
        if a[1] == "error":
            errors.append({"md5": md, "reason": a[2]})
            continue
        if len(a) != 41 or bool(int(a[1])) != (md in checked):
            raise ValueError("속도 결과 형식")
        raw = list(map(float, a[3:39]))
        if not all(math.isfinite(v) and v >= 0 for v in raw):
            raise ValueError("유효하지 않은 점수")
        calls += int(a[39])
        reused += int(a[40])
        sampled += int(a[1])
        finished += 1
        if md in prior:
            prior_rows += 1
            for i, (v, expected) in enumerate(zip(raw[:6], prior[md], strict=True)):
                prior_max = max(prior_max, abs(v - expected))
                # 기존 report_r.py의 numpy.round(..., 8)는 곱한 뒤 짝수 반올림한다.
                if round(v * 1e8) / 1e8 != expected:
                    prior_rounded_mismatches.append(
                        {"md5": md, "axis": AXES[i % 2], "speed_percent": (98, 100, 102)[i // 2],
                         "raw": v, "reference": expected}
                    )
        for j, axis in enumerate(AXES):
            display = math.floor(raw[2 + j] * 100 + 0.5) / 100
            if display != native_axis[md][j]:
                baseline.append(
                    {
                        "md5": md,
                        "axis": axis,
                        "native": native_axis[md][j],
                        "speed100": raw[2 + j],
                    }
                )
        for left, right in contrasts:
            pair = layout_comparison[f"{ORDERS[left]}_{ORDERS[right]}"]
            for j, axis in enumerate(AXES):
                delta = abs(raw[6 * right + 2 + j] - raw[6 * left + 2 + j])
                pair[axis]["different_before_rounding"] += int(delta != 0.0)
                pair[axis]["largest_absolute_difference"] = max(
                    pair[axis]["largest_absolute_difference"], delta
                )
        tied = {axis: {"at_zero": 0, "above_zero": 0} for axis in AXES}
        for oi, order in enumerate(ORDERS):
            for step in range(2):
                for j, axis in enumerate(AXES):
                    v0 = raw[oi * 6 + step * 2 + j]
                    v1 = raw[oi * 6 + step * 2 + j + 2]
                    delta = v1 - v0
                    state = "lower" if v1 < v0 else "higher" if v1 > v0 else "equal"
                    by[order][axis][state] += 1
                    sums[axis][state] += 1
                    if state == "equal":
                        tied[axis]["at_zero" if v0 == 0 else "above_zero"] += 1
                    if state == "lower":
                        low.append(
                            {
                                "md5": md,
                                "layout": order,
                                "step": step,
                                "axis": axis,
                                "before": v0,
                                "after": v1,
                            }
                        )
                    if state == "higher":
                        minimum[axis] = (
                            delta
                            if minimum[axis] is None
                            else min(minimum[axis], delta)
                        )
        if any(n for axis in tied.values() for n in axis.values()):
            ties.append({"md5": md, "native_disjoint_chord_transitions": disjoint_transitions[md],
                         "same_score_pairs": tied})
    return {
        "prior_native_speed_reference": {
            "path": "v53/balance/results/speed.tsv.gz",
            "sha256": sha(prior_path),
            "charts": prior_rows,
            "values": prior_rows * 6,
            "max_absolute_delta": prior_max,
            "different_at_reference_decimal8": len(prior_rounded_mismatches),
            "reference_decimal8_differences": prior_rounded_mismatches,
        },
        "input_sha256_of_sha256sums": inputs.fingerprint,
        "checkpoint": fingerprint,
        "input_charts": len(inputs),
        "completed_charts": finished,
        "unsupported_or_errors": errors,
        "baseline_display_mismatches": baseline,
        "pair_counts_per_axis": finished * len(ORDERS) * 2,
        "pre_rounding": sums,
        "by_layout": by,
        "native_speed_layout_comparison": layout_comparison,
        "smallest_positive_increase": minimum,
        "counterexamples": low,
        "same_score_charts": ties,
        "native_direct_charts": sampled,
        "native_direct_layouts": sampled * len(ORDERS),
        "direct_three_speed_axis_values": sampled * len(ORDERS) * 3 * 2,
        "unique_sample_calls": calls,
        "reused_microsecond_identical_sample_calls": reused,
    }


class Inputs(dict):
    def __init__(self, manifest):
        super().__init__()
        self.fingerprint = sha(manifest)
        for line in manifest.read_text().splitlines():
            digest, file = line.split()
            key = Path(file).stem
            if key in self:
                raise ValueError("원본 MD5 중복")
            self[key] = digest


def run(a):
    inputs = Inputs(a.root / "chart-SHA256SUMS")
    old = json.loads((HERE.parent / "results/raw-inventory.json").read_text())
    if (
        inputs.fingerprint != old["sha256_of_sorted_sha256sums"]
        or len(inputs) != old["verified"]
    ):
        raise ValueError("기준 입력과 다름")
    checkpoints = a.root / "speed"
    checkpoints.mkdir(exist_ok=True)
    selected = sorted(
        inputs, key=lambda x: hashlib.sha256(CHECK_DOMAIN + x.encode()).digest()
    )
    checked = set(selected[:16])
    fingerprint = hashlib.sha256(
        (
            inputs.fingerprint
            + sha(a.exe)
            + sha(HERE / "speed.cpp")
            + str(len(checked))
        ).encode()
    ).hexdigest()
    with (checkpoints / ".run.lock").open("a") as lock:
        if not a.report_only:
            fcntl.flock(lock, fcntl.LOCK_EX)
        with sqlite3.connect(checkpoints / (fingerprint + ".sqlite")) as db:
            db.execute(
                "create table if not exists done(md text primary key,line text not null)"
            )
            seen = {k for (k,) in db.execute("select md from done")}
            if not a.report_only:
                # 긴 채보가 처음 또는 마지막에 몰리지 않도록 고정 해시 순서로 진행한다.
                order = list(selected[16:]) + list(selected[:16])
                pending = [k for k in order if k not in seen]
                # 실제 게임의 직접 검산은 처음부터 고르게 섞는다.
                fair = pending[:]
                for i, md in enumerate(selected[:16]):
                    if md in fair:
                        fair.remove(md)
                        fair.insert(i * max(1, len(fair) // 16), md)
                batches = iter(fair[i : i + 4] for i in range(0, len(fair), 4))
                paused = False

                def interrupt(_number, _frame):
                    nonlocal paused
                    paused = True

                signal.signal(signal.SIGTERM, interrupt)
                signal.signal(signal.SIGINT, interrupt)
                config = checkpoints / "workers.txt"
                with ThreadPoolExecutor(max_workers=a.jobs) as pool:
                    active = set()
                    while True:
                        limit = (
                            min(a.jobs, int(config.read_text()))
                            if config.exists()
                            else a.jobs
                        )
                        if not 1 <= limit <= a.jobs:
                            raise ValueError("동시 실행 수 오류")
                        while (
                            not paused
                            and len(active) < limit
                            and (keys := next(batches, None)) is not None
                        ):
                            active.add(
                                pool.submit(
                                    run_batch,
                                    a.exe,
                                    a.root / "charts",
                                    inputs,
                                    checked,
                                    keys,
                                )
                            )
                        if not active:
                            break
                        complete, active = wait(active, return_when=FIRST_COMPLETED)
                        for future in complete:
                            output = future.result()
                            with db:
                                db.executemany("insert into done values(?,?)", output)
                            seen.update(k for k, _ in output)
                            if len(seen) % 80 < 4 or len(seen) == len(inputs):
                                print(len(seen), len(inputs), flush=True)
            result = report(db, a.root / "native.tsv", inputs, checked, fingerprint)
            result.update(
                {
                    "executable_sha256": sha(a.exe),
                    "speed_cpp_sha256": sha(HERE / "speed.cpp"),
                    "native_tsv_sha256": sha(a.root / "native.tsv"),
                    "direct_check_sampling": "lowest 16 SHA256(OpenLR2-raw-speed-direct-v1/ + md5)",
                    "failed_decode": [
                        e
                        for e in result["unsupported_or_errors"]
                        if e["reason"]
                        in ("unsupported or invalid chart", "SP7 입력 없음")
                    ],
                    "other_calculation_failures": [
                        e
                        for e in result["unsupported_or_errors"]
                        if e["reason"]
                        not in ("unsupported or invalid chart", "SP7 입력 없음")
                    ],
                }
            )
            destination = checkpoints / (
                "result.json"
                if result["completed_charts"] + len(result["unsupported_or_errors"])
                == len(inputs)
                else "partial.json"
            )
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=checkpoints, delete=False
            ) as out:
                json.dump(result, out, indent=2, ensure_ascii=False)
                out.write("\n")
            os.replace(out.name, destination)
            print(destination, flush=True)
            if result["counterexamples"] or result["unsupported_or_errors"] or result["baseline_display_mismatches"]:
                raise SystemExit("하락·디코드/계산 실패·원속 표시 불일치 항목을 결과 파일에서 확인하세요.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("exe", type=Path)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    p.add_argument("--report-only", action="store_true")
    a = p.parse_args()
    a.root = a.root.resolve()
    a.exe = a.exe.resolve()
    os.umask(0o077)
    run(a)
