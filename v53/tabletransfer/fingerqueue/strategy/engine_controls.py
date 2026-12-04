"""Exercise actual S judgement windows, full-chart gauge gains, recursion and input guards."""
import argparse
import json
import math
from pathlib import Path
import struct
import subprocess


def f32(value):
    return struct.unpack("f", struct.pack("f", value))[0]


def replay(exe, notes, strokes, *, rank=2, heads=2629, total=425, entry=80, gauge=1):
    rows = [f"{rank} {heads} {total} {entry} {gauge} {len(notes)} {len(strokes)}"]
    rows.extend(f"{lane} {time:.17g} {int(focus)}" for time, lane, focus in notes)
    rows.extend(f"{tick} {mask}" for tick, mask in strokes)
    result = subprocess.run([str(exe)], input="\n".join(rows) + "\n",
                            text=True, capture_output=True, check=True)
    records = []
    for line in result.stdout.splitlines():
        tick, lane, index, grade, focus, hp = line.split()
        records.append(dict(tick=int(tick), lane=int(lane), index=int(index),
                            grade=int(grade), focus=bool(int(focus)), hp=float(hp)))
    return records


def main(exe):
    counts = {"window_cases": 0, "gauge_cases": 0, "invalid_cases": 0,
              "drain_cases": 0}

    def single(offset, rank=2, **kw):
        return replay(exe, [(1000., 1, True)], [(1000 + offset, 2)], rank=rank, **kw)

    def close(actual, expected):
        assert math.isclose(actual, expected, rel_tol=0., abs_tol=1e-11), (actual, expected)

    for rank, (pg, great, good) in enumerate(((8, 24, 40), (15, 30, 60),
                                             (18, 40, 100), (21, 60, 120))):
        boundaries = [(0, 5), (pg, 5), (pg + 1, 4), (great, 4),
                      (great + 1, 3), (good, 3), (good + 1, 2), (200, 2)]
        for offset, grade in boundaries:
            for sign in (-1, 1):
                result = single(sign * offset, rank)
                assert [r["grade"] for r in result] == [grade], (rank, offset, sign, result)
                counts["window_cases"] += 1
        assert [r["grade"] for r in single(-201, rank)] == [0, 1]
        assert [r["grade"] for r in single(201, rank)] == [1]
        counts["window_cases"] += 2
    # Integer hit offsets and floating expiry are intentionally different in S.
    fractional = replay(exe, [(1000.9, 1, True)], [(1018, 2)])
    assert fractional[0]["grade"] == 5
    fractional = replay(exe, [(1000.9, 1, True)], [(1201, 2)])
    assert fractional[0]["grade"] == 1
    counts["window_cases"] += 2
    consumed = replay(exe, [(1000., 1, True), (1150., 1, True)], [(1150, 2)])
    assert [(r["index"], r["grade"]) for r in consumed] == [(0, 2), (1, 5)]
    preserved = replay(exe, [(1000., 1, True)], [(799, 2), (1000, 2)])
    assert [(r["index"], r["grade"]) for r in preserved] == [(0, 0), (0, 5)]
    counts["window_cases"] += 2

    for entry, expected in ((31.99, 25.99), (32., 22.), (2., 0.)):
        result = replay(exe, [(1000., 1, True)], [], entry=entry)
        close(result[0]["hp"], expected)
        counts["gauge_cases"] += 1
    # Same chart metadata, even when replaying only one note.
    for offset, gain in ((0, .1), (25, .1), (50, .05), (150, -6.)):
        close(single(offset)[0]["hp"], 80 + gain)
        counts["gauge_cases"] += 1
    close(single(-201)[0]["hp"], 78.)
    # Low TOTAL multiplies HARD loss, not the input-plan press count.
    low_total = replay(exe, [(1000., 1, True)], [], total=96)
    close(low_total[0]["hp"], 0.)
    counts["gauge_cases"] += 2

    gain = f32(415 / f32(2120)) * 1.2
    good_gain = f32(415 / f32(4240)) * 1.2
    for offset, delta in ((0, gain), (25, gain), (50, good_gain), (150, -3.2)):
        close(single(offset, heads=2120, total=415, gauge=3)[0]["hp"], 80 + delta)
        counts["gauge_cases"] += 1
    easy_miss = replay(exe, [(1000., 1, True)], [], heads=2120, total=415, gauge=3, entry=31.99)
    close(easy_miss[0]["hp"], 31.99 - 4.800000000000001)
    close(single(-201, heads=2120, total=415, gauge=3)[0]["hp"], 78.4)
    counts["gauge_cases"] += 2
    for entry, offset, expected in ((2., 150, 2.), (99.99, 0, 100.)):
        close(single(offset, heads=2120, total=415, gauge=3, entry=entry)[0]["hp"], expected)
        counts["gauge_cases"] += 1
    # A miss cannot permanently kill EASY; the next exact note restores HP.
    sequence = [(1000., 1, True), (1500., 1, True)]
    easy = replay(exe, sequence, [(1500, 2)], heads=2120, total=415, gauge=3, entry=2.)
    hard = replay(exe, sequence, [(1500, 2)], heads=2120, total=415, gauge=1, entry=2.)
    assert [r["grade"] for r in easy] == [1, 5] and len(hard) == 1
    close(easy[-1]["hp"], 2. + gain)
    counts["gauge_cases"] += 2
    for size in (255, 256):
        notes = [(1000. + i * 400, 1, True) for i in range(size)]
        keys = [(int(t), 2) for t, _, _ in notes]
        rows = replay(exe, notes, keys, heads=2120, total=415, gauge=3, entry=20.)
        close(rows[-1]["hp"], 20. + size * gain)
        assert (rows[-1]["hp"] >= 80.) == (size == 256)
        counts["gauge_cases"] += 1
    context = replay(exe, [(500., 1, False), (1000., 1, True)], [(500, 2), (1000, 2)],
                     heads=2120, total=415, gauge=3)
    close(context[0]["hp"], 80.)
    close(context[1]["hp"], 80. + gain)
    counts["gauge_cases"] += 1
    # Loader fallback for missing TOTAL: 1000 heads -> floor(.8 * 440) = 352.
    fallback = single(0, heads=1000, total=0, gauge=3)
    close(fallback[-1]["hp"], 80. + f32(352 / f32(1000)) * 1.2)
    counts["gauge_cases"] += 1

    # ProcSinglenote returns after one timeout per lane per tick. A sub-ms
    # same-lane queue therefore needs more than the fixed final-note + 202 ms.
    dense = [(1000.1, 1, True), (1000.2, 1, True), (1000.3, 1, True)]
    for gauge, heads, total in ((3, 3, 300), (1, 2629, 425)):
        rows = replay(exe, dense, [], heads=heads, total=total, gauge=gauge)
        assert [(r["tick"], r["index"], r["grade"]) for r in rows] == [
            (1201, 0, 1), (1202, 1, 1), (1203, 2, 1)]
        counts["drain_cases"] += 1
    # The drain may exceed the accepted input-clock ceiling, still safely
    # inside the integer polling range; no target may silently disappear.
    end = 86_400_000 - 202
    edge = [(end - .3, 1, True), (end - .2, 1, True),
            (end - .1, 1, True), (float(end), 1, True)]
    rows = replay(exe, edge, [], heads=4, total=300, gauge=3)
    assert [r["tick"] for r in rows] == [86_399_998, 86_399_999, 86_400_000, 86_400_001]
    assert [r["index"] for r in rows] == list(range(4))
    counts["drain_cases"] += 1
    # HARD still stops at death rather than draining unseen targets to POOR.
    many = [(1000. + (i + 1) / 1000, 1, True) for i in range(13)]
    rows = replay(exe, many, [], heads=2629, total=425, gauge=1)
    assert len(rows) == 10 and rows[-1]["tick"] == 1210 and rows[-1]["hp"] == 0.
    counts["drain_cases"] += 1

    invalid = (
        "2 2629 425 80 0 1 0\n1 1000 1\n",  # unsupported gauge
        "4 2629 425 80 1 1 0\n1 1000 1\n",  # unsupported RANK
        "2 2629 425 nan 1 1 0\n1 1000 1\n",
        "2 2629 425 101 1 1 0\n1 1000 1\n",
        "2 2629 425 80 1 0 0\n",
        "2 1 425 80 1 2 0\n1 1000 1\n1 2000 1\n",
        "2 2629 425 80 1 1 0\n8 1000 1\n",
        "2 2629 425 80 1 1 0\n1 inf 1\n",
        "2 2629 425 80 1 1 0\n1 -1 1\n",
        "2 2629 425 80 1 1 0\n1 86400000 1\n",
        "2 2629 425 80 1 1 0\n1 1000 2\n",
        "2 2629 425 80 1 2 0\n1 1000 1\n1 1000 1\n",
        "2 2629 425 80 1 2 0\n1 1000 1\n2 999 1\n",
        "2 2629 425 80 1 1 2\n1 1000 1\n1000 2\n1001 2\n",
        "2 2629 425 80 1 1 2\n1 1000 1\n1000 2\n1000 4\n",
        "2 2629 425 80 1 1 1\n1 1000 1\n1000 0\n",
        "2 2629 425 80 1 1 1\n1 1000 1\n1000 256\n",
        "2 2629 425 80 1 1 0\n1 1000 1\nextra\n",
    )
    for text in invalid:
        result = subprocess.run([str(exe)], input=text, text=True, capture_output=True)
        assert result.returncode != 0 and not result.stdout, (text, result)
        counts["invalid_cases"] += 1
    # Adjacent polling ticks are allowed for different physical keys.
    rows = replay(exe, [(1000., 1, True), (1001., 2, True)], [(1000, 2), (1001, 4)])
    assert [r["grade"] for r in rows] == [5, 5]
    counts["window_cases"] += 1
    print(json.dumps({"passed": True, **counts, "fit_count": 0}, sort_keys=True))
    return counts


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("engine", type=Path)
    main(ap.parse_args().engine.resolve())
