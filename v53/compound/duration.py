"""Measure burst rate and continuous exposure independently for every observed action."""
import argparse
import csv
import gzip
import itertools
from collections import defaultdict
from pathlib import Path

import numpy as np

from audit import write

WIDTHS = (.5, 1., 2., 4., 6., 12., 15., 30., 60., 90.)
RELATIVE = (.5, .7, .9)
ACTIONS = ("fresh_keys", "split_rows", "quick_rehits", "grip_rows", "scratch_heads",
           "grip_and_split_rows", "left_center_left", "right_center_left", "left_center_right", "right_center_right")
LOCAL = .5


def intervals(edges, active):
    # Runs are separated by every positive-duration drop below the requested rate.
    transitions = np.diff(active.astype(int), prepend=0, append=0)
    return [(float(edges[a]),float(edges[b])) for a,b in zip(np.where(transitions==1)[0],np.where(transitions==-1)[0])]


def overlap(a, b):
    i = j = 0
    total = 0.
    while i < len(a) and j < len(b):
        total += max(0., min(a[i][1],b[j][1]) - max(a[i][0],b[j][0]))
        if a[i][1] <= b[j][1]:
            i += 1
        else:
            j += 1
    return total


def read_events(path):
    opener = gzip.open if path.suffix == ".gz" else open
    result = defaultdict(list)
    with opener(path,"rt") as f:
        for row in csv.DictReader(f,delimiter="\t"):
            result[row["md5"]].append([float(row["time_s"]), *[int(row[k]) for k in ACTIONS]])
    return result


def analyze(md, event_rows, absolute=None, widths=WIDTHS):
    data = np.asarray(event_rows, dtype=float)
    times = data[:,0]
    if np.any(np.diff(times)<0) or times[0]<0:
        raise ValueError("unordered onset times")
    end = times[-1]
    prefix = np.vstack((np.zeros(len(ACTIONS)),np.cumsum(data[:,1:],axis=0)))
    # The centred local rate is piecewise constant. Calculate its actual breakpoints
    # to avoid rounding a half-second burst to the preceding half-second grid.
    edges = np.unique(np.clip(np.r_[0., times-LOCAL/2, times+LOCAL/2, end], 0., end).round(8))
    centers = (edges[:-1]+edges[1:])/2
    def counts(starts, width):
        left = np.searchsorted(times, starts-1.e-8)
        right = np.searchsorted(times, starts+width-1.e-8)
        return prefix[right] - prefix[left]
    rates = counts(centers-LOCAL/2, LOCAL)/LOCAL
    span = []
    segments = []
    coactive = []
    if not len(rates):
        return span, segments, coactive
    max_rate = rates.max(axis=0)
    main_runs = {}
    for j,action in enumerate(ACTIONS):
        thresholds = [("relative", f, max_rate[j]*f) for f in RELATIVE]
        if absolute and action in absolute:
            thresholds.append(("absolute", None, absolute[action]))
        for kind, fraction, threshold in thresholds:
            high = (rates[:,j]>=threshold-1.e-8) & (rates[:,j]>0)
            runs = intervals(edges, high)
            total = sum(b-a for a,b in runs)
            start, stop = max(runs, key=lambda p:p[1]-p[0], default=(0.,0.))
            segments.append([md,action,kind,fraction if fraction is not None else "NA",
                             round(threshold,5),max_rate[j],len(runs),round(total,6),
                             round(stop-start,6),round(start,6),round(stop,6)])
            if kind=="relative" and fraction==.7:
                main_runs[action]=runs
    for width in widths:
        if end+1.e-8 < width:
            continue
        # For discrete nonnegative contacts an optimum can begin on its first
        # event. Include both track boundaries, with the final onset in the last window.
        starts = np.unique(np.clip(np.r_[0.,times,end-width+1.e-7],0.,end-width+1.e-7))
        demand = counts(starts,width)/width
        for j,action in enumerate(ACTIONS):
            best = int(demand[:,j].argmax())
            s = max(0.,min(float(starts[best]),end-width))
            support = overlap([(s,s+width)],main_runs[action])
            span.append([md,action,width,round(float(demand[best,j]),6),round(s,6),round(support,6)])
    for a,b in itertools.combinations(ACTIONS[:5],2):
        ra,rb=main_runs[a],main_runs[b]
        together=overlap(ra,rb)
        if not ra or not rb:
            status="missing_action"
        else:
            status="overlap" if together>1.e-7 else "separate"
        coactive.append([md,a,b,status,round(together,6)])
    return span, segments, coactive


def run(events, dest, absolute=None, widths=WIDTHS):
    dest.mkdir(exist_ok=True,parents=True)
    spans, runs, overlaps = [], [], []
    for key, rows in sorted(read_events(events).items()):
        a,b,c = analyze(key,rows,absolute,widths)
        spans.extend(a)
        runs.extend(b)
        overlaps.extend(c)
    write(dest/"time-scales.tsv.gz", ["md5","action","window_s","max_rate_per_s","start_s","s_at_70pct_in_window"], spans)
    write(dest/"continuous.tsv.gz", ["md5","action","threshold_type","fraction","cutoff_per_s","peak_half_second_rate",
          "n_bouts","total_above_s","longest_s","longest_start_s","longest_end_s"], runs)
    write(dest/"overlap.tsv.gz", ["md5","action_a","action_b","relationship_at_70pct","shared_s"], overlaps)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("events", type=Path)
    p.add_argument("dest", type=Path)
    p.add_argument("--rate",nargs=2,action="append",metavar=("ACTION","CONTACTS_PER_SECOND"),default=[])
    p.add_argument("--window",type=float,action="append",default=[],help="additional window in seconds")
    args=p.parse_args()
    limits = {name:float(value) for name,value in args.rate}
    if any(key not in ACTIONS or not np.isfinite(value) or value<=0 for key,value in limits.items()):
        p.error("rates must be finite positive values for an exported action")
    if any(not np.isfinite(w) or w<=0 for w in args.window):
        p.error("windows must be positive and finite")
    run(args.events,args.dest,limits,sorted(set(WIDTHS).union(args.window)))
