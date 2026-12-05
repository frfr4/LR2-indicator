"""Generate SP7 physical controls for NOTES/DELAY separation, without score labels.

Each density-matched block contains 12 keyboard heads in 3/4 beat. Thus at
133 BPM the six-row, two-note rolls have exactly 56.390977 ms between rows.
The examples describe seven-key motions; they are not four-key MSD targets.
"""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import hashlib
from itertools import combinations
import json
from math import lcm
from pathlib import Path
import random

ORDERS = ("1234567", "7654321", "1357246", "6427531", "1324657", "7564231")
BPMS = (60, 90, 133, 180, 240, 360)
CHANNELS = ("11", "12", "13", "14", "15", "18", "19", "16")
PERIOD = Fraction(3, 4)
START = Fraction(4)
JS = (3, 16, 36, 8, 65, 2, 24, 64)  # widths 2,1,2,1,2,1,2,1; no adjacent shared keys
HS = (7, 16, 104, 2, 21, 32)          # widths 3,1,3,1,3,1; no adjacent shared keys


def bits(mask):
    return [1 << key for key in range(7) if mask & (1 << key)]


def sequence(masks, cycles):
    return [(START + block * PERIOD + PERIOD * i / len(masks), mask)
            for block in range(cycles) for i, mask in enumerate(masks)]


def split_rows(events, offset):
    """Preserve every original lane head; move chord members to distinct beats."""
    return [(beat + i * offset, key) for beat, mask in events for i, key in enumerate(bits(mask))]


def random_wide(cycles):
    rng = random.Random(20261205)
    result, prior = [], 0
    for block in range(cycles):
        for i, width in enumerate((2, 3, 2, 3, 2)):
            available = [key for key in range(7) if not prior & (1 << key)]
            choices = [sum(1 << key for key in keys) for keys in combinations(available, width)]
            # Two-note rows are a real two-finger grip in one reference hand.
            # Other layouts deliberately change this geometry.
            if width == 2:
                choices = [mask for mask in choices if (mask & 7).bit_count() == 2
                           or (mask & 120).bit_count() == 2]
            if not choices:
                raise ValueError("wide-grip construction has no legal next row")
            mask = rng.choice(choices)
            result.append((START + block * PERIOD + PERIOD * i / 5, mask))
            prior = mask
    return result


def cases(cycles):
    body_end = START + cycles * PERIOD
    js, hs = sequence(JS, cycles), sequence(HS, cycles)
    js_flat = tuple(key for mask in JS for key in bits(mask))
    hs_flat = tuple(key for mask in HS for key in bits(mask))
    raw = {}

    def add(name, events, meaning, notes_probe, family="equal_heads_and_span", end=body_end, boundary_mask=64):
        # A one-note marker would turn a pure two-note exercise into a small JS
        # transition. Use two-note markers for those controls, replacing the first
        # two-head body row so the full-chart head count and span stay matched.
        if boundary_mask.bit_count() == 2:
            if events[0][1].bit_count() != 2:
                raise ValueError("two-head marker cannot replace the first body row")
            events = events[1:]
        raw[name] = dict(events=[(Fraction(0), boundary_mask), *events, (end, boundary_mask)],
                         meaning=meaning, notes_probe=notes_probe, family=family,
                         body=[str(START), str(body_end)], boundary_mask=boundary_mask)

    add("jumpstream_2_1", js, "Alternating two-key moving grips and single notes; true 2-1-2-1 rows.", "positive")
    add("handstream_3_1", hs, "Alternating three-key moving grips and single notes.", "positive")
    add("single_js_order", sequence(js_flat, cycles), "JS lane-head order spread uniformly into single rows; DELAY motion.", "negative_single_stream")
    add("single_hs_order", sequence(hs_flat, cycles), "HS lane-head order spread uniformly into single rows; DELAY motion.", "negative_single_stream")
    add("paired_two_note_roll", sequence((17, 34, 68, 17, 34, 68), cycles),
        "Two parallel single-finger rolls: 1+5, 2+6, 3+7; reference layout is always one key per hand.",
        "diagnostic_parallel_single_roll_reference_layout", boundary_mask=17)
    add("cyclic_two_note_roll", sequence((3, 12, 48, 65, 6, 24), cycles),
        "Uniform two-note rotation with adjacent disjoint rows; compare hand geometry with the paired roll.",
        "diagnostic_two_note_flow_vs_split", boundary_mask=3)
    add("wide_chords_2_3", random_wide(cycles),
        "Seeded changing 2/3-key grips; two-key rows stay within one reference hand, adjacent rows share no keys.", "positive_wide_flow")
    add("single_jack", sequence((1,) * 12, cycles), "One lane repeats continuously; JACK motion without chord flow.", "negative_pure_jack", boundary_mask=1)
    add("fixed_pair_chordjack", sequence((3,) * 6, cycles),
        "The same two-key grip repeats; CHORD and JACK may both contribute.", "negative_fixed_grip", boundary_mask=3)
    add("short_rehit_handoff", sequence((1, 1, 2, 2, 2, 4, 4, 8, 8, 8, 16, 16), cycles),
        "Two- and three-hit groups handed to other lanes; TECH/jack context, never a four-hit lane anchor.", "negative_single_rehit")
    delayed = [(START + block * PERIOD + PERIOD * (i // 2) / 6 + (Fraction(1, 96) if i % 2 else 0), key)
               for block in range(cycles) for i, key in enumerate(js_flat)]
    add("paired_offset_singles", delayed, "Distinct single rows alternate short and long gaps; no original chord.", "diagnostic_offset_stream")
    for base, events in (("js", js), ("hs", hs)):
        for name, offset in (("near", Fraction(1, 960)), ("offset", Fraction(1, 96))):
            add(f"{base}_split_{name}", split_rows(events, offset),
                f"Every {base.upper()} chord split into original distinct onsets by {offset} beat; original heads and per-lane order preserved.",
                "diagnostic_no_original_simultaneity")

    suffix_start = body_end + 16
    suffix_beats = Fraction(12)
    end = suffix_start + suffix_beats + 4
    count = int(32 * suffix_beats)
    singles = [(suffix_start + Fraction(i, 32), hs_flat[i % len(hs_flat)]) for i in range(count)]
    offsets = [(suffix_start + Fraction(i // 2, 16) + (Fraction(1, 192) if i % 2 else 0),
                hs_flat[i % len(hs_flat)]) for i in range(count)]
    jack = [(beat, 1) for beat, _ in singles]
    for name, suffix in (("blank", []), ("singles", singles), ("delay", offsets), ("jack", jack)):
        add("hs_then_" + name, hs + suffix,
            "Unchanged HS body, 16-beat rest, then " + name + "; all four cases share the same final marker.",
            "same_hs_notes_before_unrelated_suffix", family="suffix_independence", end=end)
    add("js_plus_scratch", [(beat, mask | (128 if i % 4 == 0 else 0)) for i, (beat, mask) in enumerate(js)],
        "Exact JS keyboard clock with extra turntable onsets; keyboard NOTES attribution stays separate.",
        "same_js_keyboard_notes", family="scratch_independence")
    return raw


def remap(mask, order):
    return (mask & 128) | sum(1 << slot for slot, original in enumerate(order)
                              if mask & (1 << (int(original) - 1)))


def rows(events):
    merged = {}
    for beat, mask in events:
        if beat < 0 or not 0 < mask < 256 or merged.get(beat, 0) & mask:
            raise ValueError("invalid or duplicated synthetic lane head")
        merged[beat] = merged.get(beat, 0) | mask
    return sorted(merged.items())


def structural(events):
    keyboard = [(beat, mask & 127) for beat, mask in events if mask & 127]
    same_lane = [Counter() for _ in range(7)]
    last = {}
    for beat, mask in keyboard:
        for lane in range(7):
            if mask & (1 << lane):
                if lane in last:
                    same_lane[lane][str(beat - last[lane])] += 1
                last[lane] = beat
    widths = Counter(mask.bit_count() for _, mask in keyboard)
    by_hand = [[mask & 7, mask & 120] for _, mask in keyboard]
    return dict(key_heads=sum(mask.bit_count() for _, mask in keyboard),
                scratches=sum(bool(mask & 128) for _, mask in events),
                first_beat=str(events[0][0]), last_beat=str(events[-1][0]),
                keyboard_rows=len(keyboard), row_widths={str(k): widths[k] for k in sorted(widths)},
                adjacent_repeated_heads=sum((a[1] & b[1]).bit_count() for a, b in zip(keyboard, keyboard[1:])),
                one_plus_one_rows=sum(a.bit_count() == b.bit_count() == 1 for a, b in by_hand),
                same_hand_multi_rows=sum(max(a.bit_count(), b.bit_count()) >= 2 for a, b in by_hand),
                lane_heads=[sum(bool(mask & (1 << lane)) for _, mask in keyboard) for lane in range(7)],
                per_lane_gap_histograms=[dict(sorted(counter.items())) for counter in same_lane])


def bms(events, bpm, title):
    bins = defaultdict(list)
    for beat, mask in events:
        bar = int(beat // 4)
        position = (beat - 4 * bar) / 4
        for key, channel in enumerate(CHANNELS):
            if mask & (1 << key):
                bins[bar, channel].append(position)
    lines = ["#PLAYER 1", "#TITLE " + title, "#ARTIST OpenLR2 synthetic physical control",
             "#RANK 2", "#BPM " + str(bpm), "#TOTAL 400", "#WAV01 silent.wav"]
    for (bar, channel), positions in sorted(bins.items()):
        if bar > 999:
            raise ValueError("synthetic chart exceeds three-digit BMS bar range")
        size = lcm(*(position.denominator for position in positions))
        tokens = ["00"] * size
        for position in positions:
            index = position * size
            if index.denominator != 1 or tokens[int(index)] != "00":
                raise ValueError("BMS serialization lost an original lane head")
            tokens[int(index)] = "01"
        lines.append(f"#{bar:03}{channel}:" + "".join(tokens))
    return ("\n".join(lines) + "\n").encode("ascii")


def generate(destination, cycles=32, bpms=BPMS, orders=ORDERS):
    if cycles < 1 or not bpms or any(b <= 0 for b in bpms):
        raise ValueError("positive cycles and tempos required")
    if not orders or any(sorted(order) != list("1234567") for order in orders):
        raise ValueError("orders must be seven-key permutations")
    destination.mkdir(parents=True, exist_ok=True)
    charts = destination / "charts"
    charts.mkdir(exist_ok=True)
    result = dict(schema="openlr2-notes-separation-controls-1", cycles=cycles,
                  bpms=list(bpms), orders=list(orders), keyboard_heads_per_block=12,
                  block_beats=str(PERIOD), generator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  interpretation=["Semantic probes, not calibrated scores or actual player labels.",
                                  "7-key moving grips are compared directly; no 4-key projection is a 7-key ground truth.",
                                  "Physical left-to-right order changes hands, not original beat, lane rehit gaps or TOTAL.",
                                  "Two-note-only controls replace their first body row with two-note endpoint markers, keeping equal full-chart heads and span without fake JS transitions.",
                                  "Pure single streams and parallel one-key-per-hand rolls must not become NOTES merely from density.",
                                  "No cap, competing-axis subtraction, per-song exception or target score is specified."],
                  contrasts=[
                      dict(kind="same_heads_span_and_lane_order", before="jumpstream_2_1", after="single_js_order"),
                      dict(kind="same_heads_span_and_lane_order", before="handstream_3_1", after="single_hs_order"),
                      dict(kind="same_density_different_motion", cases=["paired_two_note_roll", "cyclic_two_note_roll", "jumpstream_2_1", "handstream_3_1", "wide_chords_2_3", "single_jack", "fixed_pair_chordjack", "short_rehit_handoff"]),
                      dict(kind="original_simultaneity", before="jumpstream_2_1", after=["js_split_near", "js_split_offset"]),
                      dict(kind="original_simultaneity", before="handstream_3_1", after=["hs_split_near", "hs_split_offset"]),
                      dict(kind="notes_suffix_independence", before="hs_then_blank", after=["hs_then_singles", "hs_then_delay", "hs_then_jack"]),
                      dict(kind="keyboard_scratch_independence", before="jumpstream_2_1", after="js_plus_scratch")],
                  charts=[])
    fixtures = cases(cycles)
    matched = set()
    for name, case in fixtures.items():
        original = rows(case["events"])
        original_stats = structural(original)
        if case["family"] == "equal_heads_and_span":
            matched.add((original_stats["key_heads"], original_stats["first_beat"], original_stats["last_beat"]))
        for order in orders:
            moved = rows([(beat, remap(mask, order)) for beat, mask in original])
            stats = structural(moved)
            for field in ("key_heads", "scratches", "first_beat", "last_beat", "keyboard_rows", "row_widths", "adjacent_repeated_heads"):
                if stats[field] != original_stats[field]:
                    raise ValueError("layout changed invariant " + field)
            for slot, original_lane in enumerate(order):
                j = int(original_lane) - 1
                if stats["lane_heads"][slot] != original_stats["lane_heads"][j] or stats["per_lane_gap_histograms"][slot] != original_stats["per_lane_gap_histograms"][j]:
                    raise ValueError("layout changed a key's rehit clock")
            for bpm in bpms:
                raw = bms(moved, bpm, f"NOTES control {name} {order}")
                md = hashlib.md5(raw).hexdigest()
                path = charts / (md + ".bms")
                if path.exists() and path.read_bytes() != raw:
                    raise ValueError("existing synthetic source differs")
                path.write_bytes(raw)
                span = float(Fraction(stats["last_beat"]) - Fraction(stats["first_beat"])) * 60 / bpm
                result["charts"].append(dict(case=f"{name}_bpm{bpm}_{order}", pattern=name, bpm=bpm,
                                             order=order, path="charts/" + path.name, md5=md,
                                             sha256=hashlib.sha256(raw).hexdigest(), rank=2, total=400,
                                             span_seconds=span, keyboard_notes_per_second=stats["key_heads"] / span,
                                             body_beats=case["body"], meaning=case["meaning"],
                                             boundary_mask_original=case["boundary_mask"],
                                             notes_probe=case["notes_probe"], family=case["family"], **stats))
    if len(matched) != 1 or next(iter(matched))[0] != cycles * 12 + 2:
        raise ValueError("density controls do not have equal keyboard heads and span")
    manifest = destination / "controls.json"
    manifest.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(len(result["charts"]), "synthetic charts;", len(fixtures), "patterns; matched heads/span", next(iter(matched)))
    print(manifest)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cycles", type=int, default=32)
    parser.add_argument("--bpms", type=int, nargs="+", default=list(BPMS))
    parser.add_argument("--orders", nargs="+", default=list(ORDERS))
    args = parser.parse_args()
    generate(args.output.resolve(), args.cycles, tuple(args.bpms), tuple(args.orders))
