"""Explicit physical input plans for an unchanged, decoded SP7 chart.

This study supports ordinary notes, integer TOTAL, constant BPM, original bar
lengths, and standard RANK 0..3. Unsupported charts fail before construction. The
engine judges original targets; target-to-press associations are only an audit.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import math
from pathlib import Path
import re
import subprocess

GOOD_MS = {0: 40, 1: 60, 2: 100, 3: 120}
METHODS = ("exact", "eighth_start", "eighth_mid", "eighth_split", "window_good")


@dataclass(frozen=True)
class Target:
    id: int
    beat: Fraction
    time: float  # original seconds, before rate conversion
    lane: int    # keys 1..7; scratch 8


def nearest(ms):
    return math.floor(ms + 0.5)


def load_chart(path, source, expected_sha=None):
    path = Path(path)
    raw = path.read_bytes()
    md = hashlib.md5(raw).hexdigest()
    sha = hashlib.sha256(raw).hexdigest()
    if path.stem != md or (expected_sha is not None and sha != expected_sha):
        raise ValueError("source checksum mismatch")
    if re.search(rb"(?im)^\s*#(?:RANDOM|SETRANDOM|IF|ELSEIF|ELSE|ENDIF|ENDRANDOM|EXRANK|DEFEXRANK)\b", raw):
        raise ValueError("conditional/extended judgement chart unsupported")
    if re.search(rb"(?im)^\s*#PLAYER\s+(?!1\s*$)\d+", raw):
        raise ValueError("non-SP chart unsupported")
    bars, lengths, source_cells = [], {}, []
    lanes = {b"11":1, b"12":2, b"13":3, b"14":4, b"15":5, b"18":6, b"19":7, b"16":8}
    for line in raw.splitlines():
        m = re.match(rb"\s*#(\d{3})([0-9A-Za-z]{2}):\s*(\S+)", line)
        if not m:
            continue
        bars.append(int(m[1]))
        channel = m[2].upper()
        if channel == b"02":
            length = Fraction(m[3].decode()) * 4
            if length <= 0:
                raise ValueError("invalid bar length")
            lengths[int(m[1])] = length
        if channel[:1] in (b"2", b"4", b"5", b"6", b"D", b"E") and m[3].strip(b"0"):
            raise ValueError("DP/hold/mine/invisible-DP channel unsupported")
        if channel in lanes:
            if len(m[3]) % 2:
                raise ValueError("odd-length ordinary note row unsupported")
            for offset in range(0, len(m[3]), 2):
                if m[3][offset:offset+2] != b"00":
                    source_cells.append((int(m[1]), Fraction(offset, len(m[3])), lanes[channel]))
    if not bars:
        raise ValueError("source has no BMS measures")
    bar_beats = [Fraction(0)]
    for bar in range(max(bars)+1):
        bar_beats.append(bar_beats[-1]+lengths.get(bar, Fraction(4)))
    lines = subprocess.check_output([str(source), str(path)], text=True).splitlines()
    metadata, bpms, stops, targets = [], [], [], []
    for line in lines:
        tag, *values = line.split()
        if tag == "M":
            metadata.append(values)
        elif tag == "B":
            bpms.append(tuple(map(float, values)))
        elif tag == "P":
            stops.append(values)
        elif tag == "N":
            i, beat, start, end, lane = values
            if float(start) != float(end):
                raise ValueError("long notes unsupported")
            targets.append(Target(int(i), Fraction(beat), float(start), int(lane)))
        else:
            raise ValueError("unexpected source record")
    if len(metadata) != 1 or len(bpms) != 1 or bpms[0][0] != 0 or stops:
        raise ValueError("constant-BPM source required")
    rank, total, heads = int(metadata[0][0]), float(metadata[0][1]), int(metadata[0][2])
    if rank not in GOOD_MS or not math.isfinite(total) or total <= 0 or total != int(total):
        raise ValueError("standard RANK and positive integer TOTAL required")
    bpm = bpms[0][1]
    if not math.isfinite(bpm) or bpm <= 0 or not targets or heads != len(targets):
        raise ValueError("invalid source metadata")
    if len({n.id for n in targets}) != heads or any(n.lane not in range(1, 9) for n in targets):
        raise ValueError("invalid target identity")
    # Keep exact source positions for measure membership. Approximating decoded
    # doubles by a small-denominator Fraction can move a downbeat across a long
    # decimal measure boundary even while its time error is below two us.
    exact = defaultdict(set)
    for bar, fraction, lane in source_cells:
        exact[lane].add(bar_beats[bar]+fraction*(bar_beats[bar+1]-bar_beats[bar]))
    aligned = []
    for lane in range(1, 9):
        original = sorted(exact[lane])
        decoded = sorted((n for n in targets if n.lane == lane), key=lambda n:n.time)
        if len(original) != len(decoded):
            raise ValueError("raw ordinary-note and S judged targets differ")
        for beat, n in zip(original, decoded):
            if abs(float(beat)-float(n.beat)) > max(1e-10, abs(float(beat))*1e-12):
                raise ValueError("raw musical position and S decoder disagree")
            aligned.append(Target(n.id, beat, n.time, lane))
    targets = aligned
    error = max(abs(float(n.beat)*60/bpm-n.time) for n in targets)
    if error > 2e-6:
        raise ValueError("original decoded and musical clocks differ")
    return dict(md5=md, sha256=sha, rank=rank, total=int(total), heads=heads, bpm=bpm,
                bars=max(bars)+1, clock_error_s=error,
                bar_beats=bar_beats, nonstandard_bars=sum(v != 4 for v in lengths.values()),
                targets=sorted(targets, key=lambda n: (n.time, n.lane)))


def plan(targets, bpm, rank, rate, method, start_beat, amplitude=0, phase=1):
    if method not in METHODS or not math.isfinite(rate) or rate <= 0:
        raise ValueError("invalid method/rate")
    if amplitude < 0 or not math.isfinite(amplitude) or phase not in (-1, 1):
        raise ValueError("invalid timing perturbation")
    rows = defaultdict(list)
    scratches = []
    for n in targets:
        (scratches if n.lane == 8 else rows[n.beat]).append(n)
    rows = sorted(rows.items())
    groups = []
    if method == "exact":
        groups = [(float(beat)*60000/bpm/rate, notes) for beat, notes in rows]
    elif method in ("eighth_start", "eighth_mid", "eighth_split"):
        cells = defaultdict(list)
        for beat, notes in rows:
            cells[(beat-start_beat)//Fraction(1, 2)].append((beat, notes))
        for cell, members in sorted(cells.items()):
            if method != "eighth_split":
                offset = Fraction(1, 8) if method == "eighth_mid" else 0
                t = float(start_beat+cell*Fraction(1, 2)+offset)*60000/bpm/rate
                groups.append((t, [n for _, notes in members for n in notes]))
                continue
            # Within each regular eighth cell, split before a repeated key.
            # Each remaining subgroup is played at its two endpoint midpoint.
            pending, used = [], set()
            for _, notes in members:
                keys = {n.lane for n in notes}
                if used & keys:
                    groups.append(((pending[0].time+pending[-1].time)*500/rate, pending))
                    pending, used = [], set()
                pending.extend(notes)
                used |= keys
            if pending:
                groups.append(((pending[0].time+pending[-1].time)*500/rate, pending))
    else:
        # A chart-aware timing-window control, not a claimed human optimum.
        pending, used = [], set()
        for _, notes in rows:
            keys = {n.lane for n in notes}
            if pending and (used & keys or (notes[0].time-pending[0].time)*1000/rate > 2*GOOD_MS[rank]+1e-7):
                groups.append(((pending[0].time+pending[-1].time)*500/rate, pending))
                pending, used = [], set()
            pending.extend(notes)
            used |= keys
        if pending:
            groups.append(((pending[0].time+pending[-1].time)*500/rate, pending))
    actions, assignments, logical = {}, [], []

    def add(time, notes):
        tick = nearest(time)
        mask = sum(1 << (lane % 8) for lane in {n.lane for n in notes})
        if tick < 0 or actions.get(tick, 0) & mask:
            raise ValueError("overlapping/negative physical press")
        actions[tick] = actions.get(tick, 0) | mask
        logical.append((tick, notes))
        counts = Counter(n.lane for n in notes)
        for n in notes:
            assignments.append(dict(target_id=n.id, lane=n.lane, press_tick=tick,
                                    offset_ms=tick-n.time*1000/rate,
                                    engine_offset_ms=tick-int(n.time*1000/rate),
                                    targets_on_same_press=counts[n.lane]))

    for i, (time, notes) in enumerate(groups):
        add(time+amplitude*phase*(1 if i % 2 == 0 else -1), notes)
    for n in scratches:
        add(n.time*1000/rate, [n])
    validate_actions(actions)
    if sorted(n["target_id"] for n in assignments) != sorted(n.id for n in targets):
        raise ValueError("original target identity lost")
    repeated = sum(len(notes)-len({n.lane for n in notes}) for _, notes in logical)
    offsets = [abs(a["offset_ms"]) for a in assignments if a["lane"] < 8]
    engine_offsets = [abs(a["engine_offset_ms"]) for a in assignments if a["lane"] < 8]
    return dict(actions=dict(sorted(actions.items())), assignments=assignments,
                original_heads=len(targets), key_groups=len(groups),
                merged_repeated_heads=repeated,
                geometric_good_margin_ms=GOOD_MS[rank]-max(offsets, default=0),
                engine_good_margin_ms=GOOD_MS[rank]-max(engine_offsets, default=0))


def validate_actions(actions):
    previous = {}
    for tick, mask in sorted(actions.items()):
        if tick < 0 or not 0 < mask < 256:
            raise ValueError("invalid physical action")
        for lane in range(8):
            if mask & (1 << lane):
                if lane in previous and tick-previous[lane] <= 1:
                    raise ValueError("same key lacks a key-up polling tick")
                previous[lane] = tick


def merge_actions(*plans):
    out = {}
    for actions in plans:
        for tick, mask in actions.items():
            if out.get(tick, 0) & mask:
                raise ValueError("context and strategy press the same key together")
            out[tick] = out.get(tick, 0) | mask
    validate_actions(out)
    return dict(sorted(out.items()))
