"""Freeze anonymous original-clock phrases from the current confirm families.

Only source membership strata, family IDs, and native phrase key_rows/key_nps
choose the cases and positions. The chart-summary lines containing S scores are
never decoded. Predictions, learned parameters, and confirm metrics are not read.
All generated case traces, PNGs, mappings, and selection records stay private.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import statistics
import subprocess

ROOT = Path(__file__).resolve().parents[2]
SEED = "OpenLR2/notesroles/anonymous-confirm/20261205/v1/"
TABLES = ("insane", "satellite", "stella")
BANDS = ("low", "middle", "high")
CONDITIONAL = re.compile(rb"(?im)^\s*#(?:RANDOM|SETRANDOM|IF|ELSEIF|ELSE|ENDIF|ENDRANDOM|SWITCH|CASE|ENDSW)\b")
PHRASE_LINE = re.compile(rb'"type"\s*:\s*"phrase"')
ASSUMPTIONS = {
    "layout": "Original 1234567; no permutation or mirror.",
    "primary_hands": {"left": [1, 2, 3], "right": [4, 5, 6, 7]},
    "alternative_hands": {"left": [1, 2, 3, 4], "right": [5, 6, 7]},
    "scratch_side": "left",
    "device": "Keyboard and beat-controller possibilities; actual player device/fingering is unknown.",
    "clock": "Unmerged original native onset timestamps; local origin is the first focused row.",
    "context": "Shaded/grey material is context; the focused interval is marked separately. Holds crossing the visible interval remain visible.",
    "scope": "Analyst observation of these passages only; not a human play or difficulty judgment."
}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def packed(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def frozen(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError("Frozen output changed: " + str(path))
        return
    with path.open("xb") as f:
        f.write(raw)


def rank(md5, purpose="chart/"):
    return hashlib.sha256((SEED + purpose + md5).encode()).hexdigest()


def quantile(values, q):
    v = sorted(values)
    at = q * (len(v) - 1)
    i = int(at)
    return v[i] + (at - i) * (v[min(i + 1, len(v) - 1)] - v[i])


def phrase_position(cache, md5):
    phrases = []
    with gzip.open(cache, "rb") as f:
        for line in f:
            # The separate chart record has S scores: do not deserialize it.
            if not PHRASE_LINE.search(line):
                continue
            r = json.loads(line)
            if r["type"] != "phrase" or r["md5"] != md5 or "native" in r:
                raise ValueError("Unexpected phrase cache identity/schema")
            if r["window_mode"] != "key_rows" or r["phrase_rows"] != 32 or r["rate"] != 1:
                raise ValueError("Expected original-rate rows32 cache")
            if r["counts"]["key_rows"] >= 16:
                nps = float(r["intensity"]["key_nps"])
                if not math.isfinite(nps) or nps <= 0:
                    raise ValueError("Invalid native physical key density")
                phrases.append({k: r[k] for k in (
                    "phrase_index", "time_start_s", "time_end_s", "counts")}
                    | {"key_nps": nps})
    if not phrases:
        raise ValueError("No native bag with at least 16 keyboard rows")
    q = quantile([r["key_nps"] for r in phrases], .75)
    selected = min(phrases, key=lambda r: (abs(r["key_nps"] - q), r["phrase_index"]))
    return selected | {"eligible_bags": len(phrases), "native_key_nps_q75": q}


def select(manifest, split, native_cache, out):
    if split["manifest_sha256"] != digest(manifest):
        raise ValueError("Split and final source manifest differ")
    charts = {r["md5"]: r for r in json.loads(manifest.read_bytes())["charts"]}
    eligible, excluded = {}, []
    for row in split["rows"]:
        if row["role"] != "confirm":
            continue
        c = charts[row["md5"]]
        if c["family"] != row["family"] or row["target"] not in (0, 1):
            raise ValueError("Confirm family/target mismatch")
        path = Path(c["path"])
        if not path.is_absolute():
            path = manifest.parent / path
        raw = path.read_bytes()
        if hashlib.md5(raw).hexdigest() != c["md5"] or hashlib.sha256(raw).hexdigest() != c["sha256"]:
            raise ValueError("Original source checksum changed")
        if CONDITIONAL.search(raw):
            excluded.append({"md5": c["md5"], "reason": "conditional_source"})
            continue
        cache = native_cache / (c["md5"] + ".jsonl.gz")
        try:
            position = phrase_position(cache, c["md5"])
        except (ValueError, FileNotFoundError) as e:
            excluded.append({"md5": c["md5"], "reason": str(e)})
            continue
        eligible[c["md5"]] = {"chart": c, "target": row["target"],
            "path": str(path), "cache_sha256": digest(cache), "position": position}
    slots = [(table, band, target) for table in TABLES for band in BANDS for target in (1, 0)]
    candidates = {}
    for slot in slots:
        table, band, target = slot
        ids = [md for md, r in eligible.items() if r["target"] == target and any(
            t["name"] == table and t["band"] == band for t in r["chart"]["tables"])]
        candidates[slot] = sorted(ids, key=rank)
    # Maximum matching of the direct strata first. One family can supply one
    # case even when the song has several variants or difficulty-table entries.
    family_options = {}
    for slot, ids in candidates.items():
        options = {}
        for md in ids:
            options.setdefault(eligible[md]["chart"]["family"], md)
        family_options[slot] = options
    owners = {}
    def match(slot, seen):
        for family in family_options[slot]:
            if family in seen:
                continue
            seen.add(family)
            if family not in owners or match(owners[family], seen):
                owners[family] = slot
                return True
        return False
    for slot in sorted(slots, key=lambda s: (len(family_options[s]), s)):
        match(slot, set())
    assigned = {slot: (family_options[slot][family], slot[1], False)
                for family, slot in owners.items()}
    used = set(owners)
    for slot in slots:
        if slot in assigned:
            continue
        table, band, target = slot
        alternatives = sorted((b for b in BANDS if b != band),
                              key=lambda b: (abs(BANDS.index(b) - BANDS.index(band)), BANDS.index(b)))
        for alternative in alternatives:
            options = candidates[(table, alternative, target)]
            md = next((k for k in options if eligible[k]["chart"]["family"] not in used), None)
            if md is not None:
                assigned[slot] = (md, alternative, True)
                used.add(eligible[md]["chart"]["family"])
                break
    case_rows = []
    for slot, (md, band, fallback) in assigned.items():
        r = eligible[md]
        c = r["chart"]
        case_rows.append({"md5": md, "sha256": c["sha256"], "family": c["family"],
            "title": c["title"], "labels": c["labels"], "tables": c["tables"],
            "requested_slot": list(slot), "actual_band": band, "fallback": fallback,
            "raw_path": r["path"], "cache_sha256": r["cache_sha256"], "position": r["position"]})
    case_rows.sort(key=lambda r: rank(r["md5"], "anonymous-order/"))
    for i, row in enumerate(case_rows, 1):
        row["case_id"] = f"case-{i:02d}"
    if len({r["family"] for r in case_rows}) != len(case_rows):
        raise ValueError("Repeated source family in anonymous panel")
    plan = {"schema": "notesroles-blind-plan-v1", "seed": SEED,
        "manifest_sha256": digest(manifest), "split_sha256": hashlib.sha256(packed(split)).hexdigest(),
        "native_cache_directory": str(native_cache), "code_sha256": digest(__file__),
        "chart_selection": "Confirm only; source table/band/registration strata; seeded MD5 ranking and maximum direct family matching. Same-table/same-role nearest-band fallback, lower band first on ties. No reused family.",
        "position_selection": "Among native rows32 bags with key_rows>=16, closest key_nps to the within-chart 75th percentile, earliest phrase_index on ties.",
        "context_rule": "Eight original simultaneous-onset rows before/after the chosen native bag; scratch-only rows and intersecting holds retained. Shorter native bags at rests/end are preserved.",
        "score_or_prediction_files_read": False, "current_model_reselection_allowed": False,
        "eligible_confirm_charts": len(eligible), "excluded": excluded,
        "slots": [{"slot": list(s), "direct_candidates": len(candidates[s]),
                   "direct_families": len(family_options[s]), "filled": s in assigned} for s in slots],
        "cases": case_rows}
    frozen(out / "selection-plan.json", packed(plan))
    return plan


def decode(source, path):
    process = subprocess.run([str(source), str(path)], capture_output=True, text=True, check=True, timeout=60)
    notes = []
    for line in process.stdout.splitlines():
        tag, *values = line.split()
        if tag in ("M", "B", "P"):
            continue
        if tag != "N" or len(values) != 5:
            raise ValueError("Unexpected native clock record")
        _, _, start, end, lane = values
        start, end, lane = float(start), float(end), int(lane)
        if not math.isfinite(start) or not math.isfinite(end) or not 1 <= lane <= 8 or end < start:
            raise ValueError("Invalid original source event")
        notes.append((start, end, lane))
    notes.sort()
    by_time = defaultdict(list)
    for note in notes:
        by_time[note[0]].append(note)
    rows = [(t, by_time[t]) for t in sorted(by_time)]
    if not rows:
        raise ValueError("Empty physical source clock")
    return notes, rows


def native_starts(rows):
    starts, history, count, previous = [0], [], 0, None
    for i, (t, notes) in enumerate(rows):
        if any(lane <= 7 for _, _, lane in notes):
            dt = t - previous if previous is not None else 0.
            rest = dt > 0 and history and dt / statistics.median(history) >= 8. - 1.e-7
            if count and (count >= 32 or rest):
                starts.append(i)
                count = 0
            count += 1
            if dt > 0:
                history.append(dt)
                history = history[-16:]
            previous = t
    return starts


def make_case(case, source):
    notes, rows = decode(source, Path(case["raw_path"]))
    starts = native_starts(rows)
    position = case["position"]
    p = position["phrase_index"]
    if p >= len(starts):
        raise ValueError("Original clock and cached bag index differ")
    first = starts[p]
    last = starts[p + 1] if p + 1 < len(starts) else len(rows)
    core = rows[first:last]
    if abs(core[0][0] - position["time_start_s"]) > 1.e-8:
        raise ValueError("Original clock and cached bag boundary differ")
    if last < len(rows) and abs(rows[last][0] - position["time_end_s"]) > 1.e-8:
        raise ValueError("Original clock and cached bag end differ")
    counts = {"rows": len(core), "key_rows": sum(any(n[2] <= 7 for n in ns) for _, ns in core),
        "key_heads": sum(len({n[2] for n in ns if n[2] <= 7}) for _, ns in core),
        "scratch_heads": sum(any(n[2] == 8 for n in ns) for _, ns in core),
        "ln_heads": sum(n[1] > n[0] for _, ns in core for n in ns),
        "key_ln_heads": sum(n[1] > n[0] and n[2] <= 7 for _, ns in core for n in ns),
        "scratch_ln_heads": sum(n[1] > n[0] and n[2] == 8 for _, ns in core for n in ns)}
    if any(counts[k] != position["counts"][k] for k in counts):
        raise ValueError("Judged original presses differ from cached native bag counts")
    begin, end = max(0, first - 8), min(len(rows), last + 8)
    origin = rows[first][0]
    times = [t for t, _ in rows[begin:end]]
    gaps = [b - a for a, b in zip(times, times[1:]) if b > a]
    margin = statistics.median(gaps) if gaps else .1
    view_start = (times[0] - origin) * 1000
    view_end = (times[-1] + margin - origin) * 1000
    presses = []
    for i in range(begin, end):
        t, ns = rows[i]
        held = {lane for start, stop, lane in notes if start < t < stop}
        presses.append({"relative_time_ms": (t - origin) * 1000,
            "original7keys": sorted({n[2] for n in ns if n[2] <= 7}),
            "width": len({n[2] for n in ns if n[2] <= 7}),
            "delta_previous_ms": (t - rows[i - 1][0]) * 1000 if i else None,
            "held_original7keys_before": sorted(held - {8}), "scratch_head": any(n[2] == 8 for n in ns),
            "scratch_held_before": 8 in held, "focus": first <= i < last})
    holds, scratch_holds = [], []
    for start, stop, lane in notes:
        if stop <= start or stop < times[0] or start > times[-1] + margin:
            continue
        hold = {"start_relative_time_ms": (start - origin) * 1000,
                "end_relative_time_ms": (stop - origin) * 1000}
        if lane == 8:
            scratch_holds.append(hold)
        else:
            holds.append({"original7key": lane, **hold})
    public = {"case_id": case["case_id"], "assumptions": ASSUMPTIONS,
        "focus_relative_time_ms": [0., (position["time_end_s"] - origin) * 1000],
        "view_relative_time_ms": [view_start, view_end], "presses": presses,
        "holds": holds, "scratch_holds": scratch_holds}
    return public, {"core_counts": counts, "before_context_rows": first - begin,
        "after_context_rows": end - last, "source_row_start": first, "source_row_end": last,
        "absolute_time_origin_s": origin, "all_original_times_unrounded": True,
        "native_bag_counts_and_clock_match": True}


def ms(value):
    if value is None:
        return "-"
    if 0 < abs(value) < .001:
        return f"{value:.2g}"
    return f"{value:.3f}"


def render(case, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    fig, (ax, listing) = plt.subplots(1, 2, figsize=(14, 13), gridspec_kw={"width_ratios": [1.05, 1.3]})
    lower, upper = case["view_relative_time_ms"]
    _, core_end = case["focus_relative_time_ms"]
    ax.axhspan(lower, min(0, upper), color="#f0f0f0", zorder=-3)
    if core_end < upper:
        ax.axhspan(core_end, upper, color="#f0f0f0", zorder=-3)
    for x in range(8):
        ax.axvline(x, color="#dddddd", lw=.7, zorder=-2)
    ax.axvline(3.5, color="#444444", ls="--", lw=1)
    colors = {0: "#7b3294", **{k: "#2166ac" if k <= 3 else "#b35806" for k in range(1, 8)}}
    for hold in case["holds"] + [{"original7key": 0, **r} for r in case["scratch_holds"]]:
        lane = hold["original7key"]
        a, b = hold["start_relative_time_ms"], hold["end_relative_time_ms"]
        ax.plot([lane, lane], [a, b], color=colors[lane], lw=5, alpha=.35, solid_capstyle="butt")
        ax.plot(lane, b, marker="o", markersize=4, color=colors[lane], fillstyle="none")
    for row in case["presses"]:
        t = row["relative_time_ms"]
        for lane in row["original7keys"] + ([0] if row["scratch_head"] else []):
            ax.plot([lane - .28, lane + .28], [t, t], lw=2.6,
                    color=colors[lane] if row["focus"] else "#999999", solid_capstyle="butt")
    ax.axhline(0, color="#333333", lw=1)
    if core_end < upper:
        ax.axhline(core_end, color="#333333", lw=1)
    ax.set_xlim(-.6, 7.6)
    ax.set_ylim(upper, lower - (upper - lower) * .015)
    ax.set_xticks(range(8), ["S", "1", "2", "3", "4", "5", "6", "7"])
    ax.xaxis.tick_top()
    ax.set_ylabel("Relative original time (ms), increasing downward")
    ax.grid(axis="y", color="#eeeeee", lw=.6)
    ax.set_title("Original timing / 123 | 4567", pad=28)
    listing.axis("off")
    lines = ["  row       t(ms)     dt(ms) keys          held       S", "  ---  ---------- ---------- ------------- ---------- -"]
    for i, row in enumerate(case["presses"], 1):
        keys = "+".join(map(str, row["original7keys"])) or "-"
        held = "+".join(map(str, row["held_original7keys_before"])) or "-"
        scratch = "H" if row["scratch_head"] else "h" if row["scratch_held_before"] else "-"
        lines.append(f"{'*' if row['focus'] else ' '} {i:02d} {ms(row['relative_time_ms']):>11} {ms(row['delta_previous_ms']):>10} {keys:<13} {held:<10} {scratch}")
    listing.text(0, 1, "\n".join(lines), family="DejaVu Sans Mono", fontsize=min(9., 610 / len(lines)), va="top", transform=listing.transAxes)
    listing.set_title("Event list: * focus; S: H=head, h=held", loc="left", pad=12)
    fig.suptitle(case["case_id"] + " | anonymous original 7-key passage", fontsize=16, y=.986)
    fig.text(.04, .022, "Primary split: left 1-3 / right 4-7. Alternative: left 1-4 / right 5-7. Scratch is left.\nKeyboard/controller and actual player fingering are not established. Grey = context; vertical spans = LN holds. JSON preserves full timestamp precision.", fontsize=9)
    fig.subplots_adjust(left=.075, right=.985, top=.92, bottom=.08, wspace=.18)
    fig.savefig(path, dpi=155, metadata={"Software": "OpenLR2 anonymous clock panel", "Title": case["case_id"]})
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("split", type=Path)
    parser.add_argument("--native-cache", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    out = args.out.resolve()
    if out.is_relative_to(ROOT):
        raise ValueError("Blind original traces and auxiliary labels must stay outside Git")
    split = json.loads(args.split.read_bytes())
    plan = select(args.manifest.resolve(), split, args.native_cache.resolve(), out)
    print(json.dumps({"selected_cases": len(plan["cases"]), "fallbacks": sum(r["fallback"] for r in plan["cases"]),
        "selection_plan_sha256": digest(out / "selection-plan.json")}), flush=True)
    reviewer = out / "reviewer"
    reviewer.mkdir(parents=True, exist_ok=True)
    cases, keys, skipped = [], [], []
    for selected in plan["cases"]:
        try:
            case, audit = make_case(selected, args.source.resolve())
        except (ValueError, subprocess.SubprocessError) as e:
            skipped.append({"case_id": selected["case_id"], "reason": str(e)})
            continue
        case_id = case["case_id"]
        jp, png = reviewer / (case_id + ".json"), reviewer / (case_id + ".png")
        frozen(jp, packed(case))
        if not png.exists():
            render(case, png)
        cases.append({"case_id": case_id, "json": jp.name, "png": png.name,
                      "json_sha256": digest(jp), "png_sha256": digest(png)})
        keys.append({**selected, "audit": audit})
    if len(cases) < 12:
        raise ValueError("Fewer than twelve clock-verified independent cases: " + json.dumps(skipped))
    frozen(reviewer / "index.json", packed({"schema": "anonymous-original-clock-panel-v1",
        "assumptions": ASSUMPTIONS, "cases": cases}))
    guide = """# Anonymous original 7-key passages

Read case JSONs and PNGs only. No source title, chart identifier, table role,
level, model output, or position-selection explanation is included here.
Each image contains an original-time view and a row list. Asterisks mark the
focused passage; grey notes are context. Rows at exactly the same original
timestamp are one simultaneous input. Nearby distinct timestamps stay distinct.
Holds are native LN intervals, including a hold that began before the view.
Scratch heads and scratch holds are separate from keys 1 through 7.

Assume original 1234567 and left scratch. The primary split is left 1-3 and
right 4-7; 1-4 / 5-7 is an explicitly alternative hypothesis. Keyboard/controller
and actual finger assignment are unknown. State split-dependent interpretations.

Judge observed JS/HS, single flow, split flow, repeated grips, lane re-hits/jacks,
mixed or unclear motion from actual time and lane evidence. Preserve uncertainty
and scope. These are analyst observations, not human gameplay judgments.
Do not look for a mapping key or predictions. Freeze observations before unblinding.
"""
    frozen(reviewer / "README.md", guide.encode())
    key = {"schema": "notesroles-private-blind-key-v1", "selection_plan_sha256": digest(out / "selection-plan.json"),
        "manifest_sha256": digest(args.manifest), "split_sha256": digest(args.split),
        "source_reader_sha256": digest(args.source), "generator_sha256": digest(__file__),
        "reviewer_index_sha256": digest(reviewer / "index.json"),
        "cases": keys, "skipped": skipped, "current_model_reselection_allowed": False,
        "S_or_model_prediction_read": False}
    frozen(out / "key.json", packed(key))
    summary = {"selected": len(plan["cases"]), "delivered": len(cases),
        "unique_families": len({r["family"] for r in keys}), "fallback_count": sum(r["fallback"] for r in keys),
        "excluded_preselection": dict(Counter(r["reason"] for r in plan["excluded"])),
        "failed_clock_validation": len(skipped), "selection_plan_sha256": digest(out / "selection-plan.json"),
        "key_sha256": digest(out / "key.json"), "reviewer_index_sha256": digest(reviewer / "index.json"),
        "S_or_model_prediction_read": False, "current_model_reselection_allowed": False}
    frozen(out / "summary.json", packed(summary))
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
