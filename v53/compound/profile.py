"""Show the shipped radar, explicit evaluations and directly observed intensity/duration for one chart."""
import argparse
import csv
import gzip
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from audit import HERE
from duration import ACTIONS, analyze, read_events
from event_timing import MOVEMENTS, compound_bouts, onset_load, profile as event_profile, read_charts


def saved_chart(key):
    with gzip.open(HERE/"results/charts.tsv.gz","rt",encoding="utf8") as f:
        return next((r for r in csv.DictReader(f,delimiter="\t") if r["md5"]==key),None)


def stored_events(key):
    with gzip.open(HERE/"results/events.tsv.gz","rt") as f:
        return [[float(row["time_s"]),*[int(row[a]) for a in ACTIONS]]
                for row in csv.DictReader(f,delimiter="\t") if row["md5"]==key]


def from_bms(source,extractor):
    data=source.read_bytes()
    key=hashlib.md5(data).hexdigest()
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        bms=root/(key+".bms")
        bms.write_bytes(data)
        path=root/"events.tsv"
        with path.open("w") as out:
            subprocess.run([str(extractor.resolve()),str(bms)],stdout=out,check=True)
        with path.open() as f:
            has_masks = "key_mask" in csv.DictReader(f,delimiter="\t").fieldnames
        raw = next(read_charts(path))[1] if has_masks else None
        return key,read_events(path)[key],raw


def main():
    p=argparse.ArgumentParser(description=__doc__)
    src=p.add_mutually_exclusive_group(required=True)
    src.add_argument("--md5")
    src.add_argument("--bms",type=Path)
    p.add_argument("--extractor",type=Path)
    p.add_argument("--action",choices=ACTIONS,default="quick_rehits")
    p.add_argument("--movement",choices=MOVEMENTS,default="same_key",help="continuous event-defined action")
    p.add_argument("--rate",type=float,help="fixed action contacts per second for comparisons between charts")
    p.add_argument("--require",nargs=2,action="append",default=[],metavar=("MOVEMENT","RATE"),
                   help="check if all given movements reach their individual rates together or in separate sections")
    args=p.parse_args()
    try:
        requirements={name:float(rate) for name,rate in args.require}
    except ValueError:
        p.error("movement rate must be numeric")
    if args.require and (len(requirements)!=len(args.require) or len(requirements)<2
                         or any(k not in MOVEMENTS or not 0<v<float("inf") for k,v in requirements.items())):
        p.error("supply distinct movements with positive finite rates")
    if args.bms and not args.extractor:p.error("--bms requires --extractor")
    if args.rate is not None and not 0<args.rate<float("inf"):p.error("--rate must be finite and positive")
    if args.bms:
        key,events,raw=from_bms(args.bms,args.extractor)
    else:
        key=args.md5.lower()
        events=stored_events(key)
        raw=next((rows for md,rows in read_charts(HERE/"results/key-events.tsv.gz") if md==key),None)
    chart=saved_chart(key)
    if not chart and not events:p.error("unknown MD5; supply the BMS for a direct measurement")
    result={"md5":key,"title":chart["title"] if chart else None,
            "radar_v53C_strong_axes":chart["strong_axes"].split("+") if chart else None,
            "mentions":chart["community_mentions"].split(",") if chart and chart["community_mentions"] else [],
            "onset_load":onset_load(raw) if raw is not None else None,
            "event_timing":event_profile(raw,args.movement,args.rate) if raw is not None else None,
            "direct_timing":None}
    if requirements:
        result["compound_event_timing"]=compound_bouts(raw,requirements) if raw is not None else None
    if events:
        cutoff={args.action:args.rate} if args.rate is not None else None
        spans,runs,pairs=analyze(key,events,cutoff)
        result["direct_timing"]={"action":args.action,
            "windows":[dict(seconds=s[2],peak_per_second=s[3],start_s=s[4]) for s in spans if s[1]==args.action],
            "bouts":[dict(basis=r[2],fraction=r[3],cutoff_per_second=r[4],n=r[6],total_s=r[7],
                           longest_s=r[8],start_s=r[9],end_s=r[10]) for r in runs if r[1]==args.action],
            "split_and_grip":next(({"relationship":r[3],"shared_s":r[4]} for r in pairs if r[1:3]==["split_rows","grip_rows"]),None)}
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":main()
