"""7키 실시간·스크롤 및 단곡 EASY 회복 진단. 공개 난도·BEST·판정 라벨을 읽지 않는다."""
import argparse
import csv
import gzip
import hashlib
import json
import math
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FINGERQUEUE = HERE.parents[1]
sys.path.insert(0, str(FINGERQUEUE / "validation"))
from cohorts import cohorts

LOOKAHEAD = (.16, .32, .64)


if not __debug__:
    raise RuntimeError("source verification requires Python without -O")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def clock(chart):
    # 이 대조는 BPM만 바뀌는 기본 스크롤에 한정한다. 정지·역행·독립 SCROLL은 따로 센다.
    tempo = np.asarray(chart["bpm_time"], dtype=float)
    t, bpm = tempo.T
    changes = chart["changes"]
    ratios = [b / a for a, b in zip(bpm, bpm[1:])]
    simple = len(changes) == len(ratios) and all(
        stop == 0 and not rev and abs(at - time) < 1e-7 and math.isclose(r, expected, rel_tol=1e-8)
        for (time, r, stop, rev), at, expected in zip(changes, t[1:], ratios))
    return t, bpm, simple


def projected(t, bpm, hits):
    # 입력이 눈앞에 오기 L초 전 당시 속도를 끝까지 유지한다고 외삽한 도착 시각 오차.
    distance = np.r_[0., np.cumsum(np.diff(t) * bpm[:-1])]
    def at(x):
        i = np.maximum(0, np.searchsorted(t, x, side="right") - 1)
        return distance[i] + (x - t[i]) * bpm[i], bpm[i]
    end, _ = at(hits)
    errors = {}
    for lead in LOOKAHEAD:
        start, speed = at(hits - lead)
        err = 1000 * ((end - start) / speed - lead)
        err[hits < lead] = np.nan
        errors[round(1000 * lead)] = err
    return errors


def summaries(weights, errors):
    valid = np.isfinite(errors)
    d = {"eligible_rows": int(valid.sum()), "eligible_heads": int(weights[valid].sum())}
    for name, lo, hi in (("gt60", 60, math.inf), ("good_band", 60, 120),
                         ("bad_band", 120, 200), ("beyond_bad", 200, math.inf)):
        size = np.abs(errors)
        mask = valid & (size > lo + 1.e-7) & (size <= hi + 1.e-7)
        d[name] = int(weights[mask].sum())
    return d


def easy_tail(times, weights, end, gain):
    left = int(np.searchsorted(times, end, side="right"))
    remaining = np.repeat(times[left:], weights[left:])
    need = math.ceil(78. / gain)
    # 같은 수의 BAD를 끝에 몰거나, 머리 번호를 기준으로 등간격 분배한다.
    def finish(n_bad, where):
        n = len(remaining)
        bad = set((int((i + 1) * n // n_bad) - 1 for i in range(n_bad))) if where == "spread" else set(range(n - n_bad, n))
        hp = 2.
        for i in range(n):
            hp = min(100., max(2., hp + (-3.2 if i in bad else gain)))
        return hp
    result = {"after": end, "remaining_heads": len(remaining), "uncapped_gain": len(remaining) * gain,
              "need_from_2": need, "reach_time": float(remaining[need - 1]) if len(remaining) >= need else None,
              "when_rest_pg_or_great": {}}
    for n_bad in [6, 7, len(remaining) // 20, len(remaining) // 10]:
        if n_bad <= len(remaining):
            result["when_rest_pg_or_great"][n_bad] = {k: finish(n_bad, k) for k in ("spread", "end")}
    return result


def details(data, t, bpm, times, w, errors, raw):
    # 4초 이상 BPM 명령 공백에서 군집을 자른다. 0초 초기 지시는 다음 군집에 합치지 않는다.
    pos = np.arange(1, len(t))
    clusters = np.split(pos, np.flatnonzero(np.diff(t[1:]) >= 4.) + 1) if len(pos) else []
    measure_lengths = {int(a): float(b) for a, b in re.findall(rb"(?im)^#(\d{3})02\s*:\s*([.\d]+)", raw)}
    if re.search(rb"(?im)^#(?:IF|RANDOM)\s", raw):
        raise ValueError("section bar numbering requires a branch-resolved source")
    beat0 = np.r_[0., np.cumsum([4 * measure_lengths.get(i, 1.) for i in range(1000)])]
    by_beat = np.asarray(data["bpm_beat"])
    assert np.array_equal(by_beat[:, 1], bpm)
    def bar(ix):
        return int(np.searchsorted(beat0, by_beat[ix, 0] + 1e-8, side="right") - 1)
    windows = []
    for g in clusters:
        lo, hi = float(t[g[0]]), float(t[g[-1]])
        mask = (times >= lo - 1e-9) & (times <= hi + 1e-9)
        windows.append({"t": [lo, hi], "bar": [bar(g[0]), bar(g[-1])], "events": len(g),
                        "bpm_new_min_max": [float(bpm[g].min()), float(bpm[g].max())],
                        "rows": int(mask.sum()), "heads": int(w[mask].sum()),
                        "row_gap_median_ms": float(np.median(np.diff(times[mask]))*1000) if mask.sum()>1 else None,
                        "projected_320": summaries(w[mask], errors[320][mask])})
    boundaries = sorted({float(times[0]), float(times[-1])} |
                        {x for row in windows for x in row["t"] if times[0] < x < times[-1]})
    phases = []
    for start, end in zip(boundaries, boundaries[1:]):
        mask = (times >= start) & ((times < end) if end < times[-1] else (times <= end))
        steps = np.diff(times[mask]) * 1000.
        heads = int(w[mask].sum())
        phases.append({"time": [start, end], "heads": heads, "rows": int(mask.sum()),
                       "rate": heads / (end-start), "chord_rows": int(np.sum(w[mask] > 1)),
                       "row_gap_median_ms": float(np.median(steps)) if len(steps) else None})
    jump = None
    if len(t) > 1:
        i = int(np.argmax(np.abs(np.diff(np.log(bpm)))))
        jump = [float(t[i+1]), float(bpm[i]), float(bpm[i+1])]
    return {"measure_length_lines": len(measure_lengths), "phases": phases, "windows": windows, "extrapolation_ms": {
        str(k): summaries(w, err) for k, err in errors.items()},
        "strongest_tempo_jump": jump,
        "easy_from_2": [easy_tail(times, w, x["t"][1], 1.2 * data["total"] / data["gauge_heads"])
                        for x in windows if x["events"] > 1]}


def measure(k, cache, original, detailed=False):
    raw = (original / (k + ".bms")).read_bytes()
    if hashlib.md5(raw).hexdigest() != k:
        raise ValueError("source digest mismatch")
    with gzip.open(cache / (k + ".json.gz"), "rt") as f:
        d = json.load(f)
    assert d["md5"] == k and d["source_sha256"] == sha(raw) and d["mode"] == 7
    edges = [(r[0], int(r[1]).bit_count()) for r in d["edges"] if r[1]]
    times, w = np.asarray(edges).T
    w = w.astype(int)
    n = int(w.sum())
    assert n == d["gauge_heads"]
    t, bpm, simple = clock(d)
    simple = simple and not re.search(rb"(?im)^#\d{3}SC\s*:", raw)
    default_total = math.floor(.8 * (200 + n/5 if n < 400 else
                                  280 + (n-400)/2.5 if n < 600 else 360 + (n-600)/5))
    out = {"effective_total": d["total"] if d["total"] > 0 else default_total, "md5": k, "source_sha256": sha(raw), "rank": d["rank"], "total": d["total"],
           "heads": n, "rows": len(w), "time": [float(times[0]), float(times[-1])],
           "bpm_min_max": [float(bpm.min()), float(bpm.max())], "bpm_events": len(t)-1,
           "positive_bpm_only": bool(simple), "all_scroll_events": len(d["changes"]),
           "ln": sum(1 for _, a, b, _, ok in d["notes"] if ok and b > a),
           "heads_per_s": n / (times[-1]-times[0]), "projected_320": None}
    if simple:
        err = projected(t, bpm, times)
        out["projected_320"] = summaries(w, err[320])
        if detailed:
            out["detail"] = details(d, t, bpm, times, w, err, raw)
    elif detailed:
        raise ValueError("selected target has unsupported scroll")
    return out


def run(private, cache, out):
    q = re.findall(r"md5=([a-f0-9]{32})", (FINGERQUEUE / "게이지비교.md").read_text())
    assert len(q) == len(set(q)) == 6
    md, fit, families, _, _ = cohorts(private)
    family = dict(zip(md, families, strict=True))
    blocked = {family[k] for k in q}
    # 옛 평가 또는 미적합 개발 차분과 연결된 확장 원곡을 대조 후보에서 제외한다.
    protected = set(families[~fit])
    excluded = blocked | protected
    ids = [str(k) for k in md[fit] if family[k] not in excluded]
    with (private / "fingerqueue-20261204/fit_md5.tsv").open() as f:
        expected = {r["md5"] for r in csv.DictReader(f, delimiter="\t")}
    assert set(md[fit]) == expected
    original = private / "identifiability-sources/charts"
    pair = [measure(k, cache, original, True) for k in q[:2]]
    pool = [measure(k, cache, original) for k in sorted(ids)]
    def group_count(items):
        return {"charts": len(items), "families": len({family[r["md5"]] for r in items})}
    def fraction(r):
        a = r["projected_320"]
        return a["gt60"] / max(1, a["eligible_heads"])
    conditions = {"constant": lambda r: r["bpm_events"] == 0,
                  "many_low": lambda r: r["bpm_events"] >= 15 and fraction(r) <= .01,
                  "changing_exposed": lambda r: r["bpm_events"] >= 2 and fraction(r) >= .05}
    controls = {}
    a = pair[0]
    used = set()
    near = lambda r: sum(math.log(r[k] / a[k])**2 for k in ("heads", "heads_per_s", "effective_total"))
    accepted = [r for r in pool if r["positive_bpm_only"]]
    for key, rule in conditions.items():
        subset = [r for r in accepted if rule(r)]
        same = [r for r in subset if r["rank"] == a["rank"]]
        example = min((r for r in same if family[r["md5"]] not in used), key=lambda r: (near(r), r["md5"]), default=None)
        if example:
            used.add(family[example["md5"]])
        controls[key] = {"all": group_count(subset), "same_rank": group_count(same), "representative": example}
    result = {"total_fit": len(md[fit]), "queried_families_removed": len(blocked), "fit_charts_touching_nonfit": sum(family[k] in protected for k in md[fit]), "pool": group_count(pool),
              "simple": group_count(accepted), "controls": controls, "pair": pair,
              "sha256_fit": sha((private / "fingerqueue-20261204/fit_md5.tsv").read_bytes()),
              "source_set_sha256": sha("".join(r["md5"] + " " + r["source_sha256"] + "\n" for r in pool).encode()),
              "script_sha256": sha(Path(__file__).read_bytes())}
    out.mkdir(mode=0o700, exist_ok=True, parents=True)
    for name, obj in [("audit.json", result), ("pool.json", pool)]:
        (out / name).write_text(json.dumps(obj, indent=1, ensure_ascii=False, allow_nan=False) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("private", "cache", "out"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    run(args.private, args.cache, args.out)
