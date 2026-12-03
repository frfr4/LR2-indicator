"""Read one eight-axis comparison by MD5, or measure an arbitrary 7-key BMS using the native candidate."""
import argparse
import csv
import gzip
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

RESULTS=Path(__file__).resolve().parent/"results"
AXES=("NOTES","TECH","DELAY","JACK","CHORD","STAMINA","SCRATCH","SOF-LAN")


def row(table,md):
    with gzip.open(RESULTS/table,"rt") as f:
        return next((r for r in csv.DictReader(f,delimiter="\t") if r["md5"]==md),None)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    src=p.add_mutually_exclusive_group(required=True)
    src.add_argument("--md5")
    src.add_argument("--bms",type=Path)
    p.add_argument("--extractor",type=Path)
    args=p.parse_args()
    measured=None
    if args.bms:
        if not args.extractor:p.error("--bms requires --extractor")
        data=args.bms.read_bytes()
        md=hashlib.md5(data).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/(md+".bms")
            path.write_bytes(data)
            key,*values=subprocess.check_output([str(args.extractor.resolve()),str(path)],text=True).split()
        if key!=md or len(values)!=8:raise ValueError("unexpected native output")
        measured=dict(zip(AXES,map(float,values)))
    else:
        md=args.md5.lower()
    stored=row("charts.tsv.gz",md)
    if not stored and measured is None:p.error("unknown MD5; supply the BMS")
    previous={a:float(stored["C_"+a]) for a in AXES} if stored else None
    cached={a:float(stored[a]) for a in AXES} if stored else None
    if measured is not None and cached is not None and measured!=cached:raise ValueError("stored and native scores differ")
    print(json.dumps({"md5":md,"title":stored["title"] if stored else None,"C":previous,
                      "candidate":measured or cached,"onsets":row("onset-counts.tsv.gz",md)},
                     ensure_ascii=False,indent=2))


if __name__=="__main__":main()
