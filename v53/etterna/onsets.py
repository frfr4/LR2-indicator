"""Directly count motions in original input order. Keep single, chord, and platter facts distinct."""
import argparse
import csv
import gzip
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"compound"))
from event_timing import read_charts, frontier, rates
from audit import write

COLUMNS=["key_rows","single_rows","two_key_rows","three_plus_rows","deck","deck_with_keys",
         "shared_chord_transitions","disjoint_chord_transitions","single_to_other_single","single_to_same_single"]


def evidence(events):
    keys=[(t,k) for t,k,_ in events if k]
    widths=[k.bit_count() for _,k in keys]
    previous=list(zip(keys,keys[1:]))
    facts=[len(keys),widths.count(1),widths.count(2),sum(w>=3 for w in widths),
           sum(s for _,_,s in events),sum(s for _,k,s in events if k)]
    chord=[(a,b) for (_,a),(_,b) in previous if min(a.bit_count(),b.bit_count())>=2]
    single=[(a,b) for (_,a),(_,b) in previous if a.bit_count()==b.bit_count()==1]
    facts += [sum(bool(a&b) for a,b in chord),sum(not a&b for a,b in chord),
              sum(a!=b for a,b in single),sum(a==b for a,b in single)]
    # Use the observed boundary times. A transition can meet both a key demand and
    # a platter demand; width alone cannot distinguish jumpstream from chordjack.
    times=[t for t,_ in keys]
    demand={name:[] for name in ("chordstream_contact","single_stream","single_jack","chordjack_contact")}
    for (_,a),(_,b) in previous:
        shared=a&b
        a_width,b_width=a.bit_count(),b.bit_count()
        cj=bool(shared and min(a_width,b_width)>=2)
        demand["chordstream_contact"].append(int(not cj and max(a_width,b_width)>=2 and a!=b))
        demand["single_stream"].append(int(a_width==b_width==1 and a!=b))
        demand["single_jack"].append(int(a_width==b_width==1 and a==b))
        demand["chordjack_contact"].append(shared.bit_count() if cj else 0)
    curves=[]
    for name,units in demand.items():
        curves.extend([name,floor,start,end,count] for floor,start,end,count in frontier(times,rates(times,units)))
    return facts,curves


def run(extracted,out):
    with gzip.open(HERE.parent/"compound/results/key-events.tsv.gz","rt") as f:
        assert "key_mask" in next(csv.reader(f,delimiter="\t"))
    events=dict(read_charts(HERE.parent/"compound/results/key-events.tsv.gz"))
    extra=dict(read_charts(extracted))
    for key,rows in extra.items():
        if key in events and events[key]!=rows:raise ValueError("conflicting input "+key)
        events[key]=rows
    write(out/"example-events.tsv.gz",["md5","time_us","key_mask","scratch_heads"],
          ([k,*event] for k,rows in sorted(extra.items()) for event in rows))
    rows=[];curves=[]
    for md,chart in sorted(events.items()):
        row,points=evidence(chart)
        rows.append([md,*row])
        curves.extend([md,*p] for p in points)
    write(out/"onset-counts.tsv.gz",["md5",*COLUMNS],rows)
    write(out/"onset-runs.tsv.gz",["md5","movement","min_rate_per_s","start_us","end_us","intervals"],curves)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("extracted",type=Path)
    parser.add_argument("out",type=Path,nargs="?",default=HERE/"results")
    args=parser.parse_args();run(args.extracted,args.out)
