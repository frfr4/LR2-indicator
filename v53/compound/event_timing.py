"""Find continuous action ranges at every observed rate, from native SP7 onset times."""
import argparse
import csv
import gzip
import itertools
import math
from pathlib import Path

from audit import HERE, write

MOVEMENTS = ("key_contacts", "same_key", "moving_grip", "new_key_timing", "uneven_new_key",
             "scratch", "left_with_center", "right_without_center", "left_without_center",
             "right_with_center", *(f"lane_{i}" for i in range(1, 8)))
MASKS = {"left_with_center": 15, "right_without_center": 112,
         "left_without_center": 7, "right_with_center": 120}
MASKS.update({f"lane_{i+1}": 1 << i for i in range(7)})


def read_charts(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if "key_mask" not in reader.fieldnames:
            raise ValueError("key masks require the current native action extractor")
        for md, rows in itertools.groupby(reader, key=lambda r: r["md5"]):
            events = []
            for row in rows:
                us = int(row["time_us"]) if "time_us" in row else round(float(row["time_s"]) * 1e6)
                mask, scratch = int(row["key_mask"]), int(row["scratch_heads"])
                if not (0 <= mask < 128 and scratch in (0, 1)):
                    raise ValueError("invalid native input")
                if not (mask or scratch):
                    continue
                if events and us < events[-1][0]:
                    raise ValueError("unsorted native input")
                if events and us == events[-1][0]:
                    _, keys, deck = events[-1]
                    events[-1] = (us, keys | mask, scratch | deck)
                else:
                    events.append((us, mask, scratch))
            yield md, events


def onset_load(events):
    """Preserve instantaneous demands even when there is no preceding input."""
    widths = [keys.bit_count() for _, keys, _ in events]
    return {
        "max_simultaneous_keys": max(widths, default=0),
        "rows_by_key_count": [widths.count(n) for n in range(8)],
        "scratch_with_keys": sum(bool(keys and scratch) for _, keys, scratch in events),
    }


def movement(events, name):
    """One interval per consecutive relevant input. Absolute seconds do not decide its identity."""
    if name == "scratch":
        points = [(t, 1) for t, _, scratch in events if scratch]
    else:
        mask = MASKS.get(name, 127)
        points = [(t, keys & mask) for t, keys, _ in events if keys & mask]
    times = [t for t, _ in points]
    if not points:
        return times, []
    if name in MASKS or name in ("scratch", "key_contacts"):
        return times, [keys.bit_count() for _, keys in points[1:]]
    work = []
    for i in range(1, len(points)):
        previous, current = points[i-1][1], points[i][1]
        shared = previous & current
        added = (current & ~previous).bit_count()
        if name == "same_key":
            units = shared.bit_count()
        elif name == "moving_grip":
            units = int(bool(shared and added and previous & ~current)
                        and previous.bit_count() >= 2 and current.bit_count() >= 2)
        elif name == "new_key_timing":
            units = added
        elif name == "uneven_new_key":
            # A shorter inner interval bounded by longer neighbours. A rest on
            # only one side does not turn a regular row into a timing contrast.
            units = 0.
            if 1 < i < len(points)-1:
                gap = times[i] - times[i-1]
                flank = min(times[i-1]-times[i-2], times[i+1]-times[i])
                if gap < flank:
                    units = added * (flank-gap) / flank
        else:
            raise ValueError("unknown movement "+name)
        work.append(units)
    return times, work


def rates(times, work):
    return [w * 1e6 / (b-a) for w,a,b in zip(work, times, times[1:])]


def groups_at_rate(times, speed, floor):
    if not math.isfinite(floor) or floor <= 0:
        raise ValueError("rate must be finite and above zero")
    runs = []
    for active, block in itertools.groupby(enumerate(speed), key=lambda v:v[1]>=floor):
        if active:
            first, _ = next(block)
            last = first
            for last, _ in block:
                pass
            runs.append((times[first], times[last+1]))
    return runs


def compound_bouts(events, requirements):
    """Intersect qualifying intervals. Report separated sections as well as true overlaps."""
    if len(requirements)<2:
        raise ValueError("at least two different movements required")
    by_action = {}
    for name, floor in requirements.items():
        times, work = movement(events,name)
        by_action[name] = groups_at_rate(times,rates(times,work),floor)
    all_groups = iter(by_action.values())
    shared = next(all_groups)
    for other in all_groups:
        intersection = []
        i = j = 0
        while i < len(shared) and j < len(other):
            a,b = shared[i]
            c,d = other[j]
            if max(a,c)<min(b,d):
                intersection.append((max(a,c),min(b,d)))
            if b<=d:
                i+=1
            if d<=b:
                j+=1
        shared=intersection
    if not all(by_action.values()):
        status = "below_requested_rate"
    elif shared:
        status = "overlap"
    else:
        status = "separate"
    return {"at_rates":requirements, "relationship":status,
            "bouts_per_movement":{k:len(v) for k,v in by_action.items()},
            "overlap_s":[[a/1e6,b/1e6] for a,b in shared]}

def frontier(times, speed):
    """Longest continuous run for every positive floor at which that maximum changes.

    Activating gap indices in descending rate order adds all possible boundaries,
    including distinct short peaks nested inside a sustained passage. Merge an entire
    equal-rate batch before emitting so identical intervals never split arbitrarily.
    """
    order = sorted((i for i, v in enumerate(speed) if v > 0), key=speed.__getitem__, reverse=True)
    # Each active component stores the opposite edge at its two endpoints.
    # Newly activated gaps only ever join neighbours at their facing endpoints.
    edge = [-1] * len(speed)
    result = []
    longest = 0
    best = (0, 0)
    for floor, same_rate in itertools.groupby(order, key=speed.__getitem__):
        for i in same_rate:
            left = edge[i-1] if i and edge[i-1] >= 0 else i
            right = edge[i+1] if i+1 < len(edge) and edge[i+1] >= 0 else i
            edge[i] = i
            edge[left], edge[right] = right, left
            duration = times[right+1]-times[left]
            if duration > longest or (duration==longest and left<best[0]):
                longest, best = duration, (left, right+1)
        if not result or longest > result[-1][2]-result[-1][1]:
            left, stop = best
            result.append((floor,times[left],times[stop],stop-left))
    return result


def profile(events, name, floor=None):
    times, work = movement(events, name)
    speed = rates(times, work)
    curve = frontier(times, speed)
    result = {
        "movement": name,
        "input_rows": len(times),
        "positive_intervals": sum(v>0 for v in speed),
        "frontier": [{"min_rate_per_s": r, "start_s": a/1e6, "end_s": b/1e6,
                      "duration_s": (b-a)/1e6, "intervals": n} for r,a,b,n in curve],
    }
    if floor is not None:
        result["rate_per_s"] = floor
        result["all_bouts_at_rate"] = [
            {"start_s":a/1e6,"end_s":b/1e6,"duration_s":(b-a)/1e6}
            for a,b in groups_at_rate(times,speed,floor)]
    return result


def run(source,dest):
    dest.mkdir(parents=True,exist_ok=True)
    summaries = []
    packed = []
    seen = set()
    for md,events in read_charts(source):
        if md in seen:
            raise ValueError("noncontiguous chart "+md)
        seen.add(md)
        packed.extend((md,*row) for row in events)
        for name in MOVEMENTS:
            times,work = movement(events,name)
            for floor,start,end,n in frontier(times,rates(times,work)):
                summaries.append((md,name,floor,start,end,end-start,n))
    write(dest/"key-events.tsv.gz",["md5","time_us","key_mask","scratch_heads"],packed)
    write(dest/"event-frontiers.tsv.gz",["md5","movement","min_rate_per_s","start_us","end_us","duration_us","intervals"],summaries)
    print(len(seen),"charts,",len(packed),"onsets,",len(summaries),"rate-duration breakpoints")


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("native_events",type=Path)
    p.add_argument("dest",type=Path,nargs="?",default=HERE/"results")
    args = p.parse_args()
    run(args.native_events,args.dest)
