"""Choose charts for direct time-resolved checks without using their radar scores."""
import argparse
import csv
import hashlib
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "v50"))
from collect import fetch_chart


def select():
    reasons = defaultdict(set)
    tags = defaultdict(set)
    with (HERE / "community-tags.tsv").open() as f:
        for item in csv.DictReader(f, delimiter="\t"):
            md = item["md5"]
            tags[md].update(item["mentioned"].split(","))
            if item["source"] in ("wiki-ten", "mallow"):
                reasons[md].add("review_example")
    reasons["330913db5edca6306dbd0443e351bb91"].add("prior_JACK_regression")
    for group in ({"SIMULTANEOUS","DELAY"}, {"JACK","SIMULTANEOUS"},
                  {"SCRATCH","DELAY"}, {"NOTES","JACK","DELAY"}):
        keys = (k for k,v in tags.items() if group <= v)
        for k in sorted(keys, key=lambda k:hashlib.sha256(("compound53/"+k).encode()).digest())[:12]:
            reasons[k].add("+".join(sorted(group)))
    with (HERE.parent / "risk/results/paired-charts.tsv").open() as f:
        for pair in csv.DictReader(f, delimiter="\t"):
            reasons[pair["outlier"]].add("1000player_outlier")
            reasons[pair["control"]].add("1000player_comparison")
    return reasons


def run(folder):
    folder.mkdir(exist_ok=True, parents=True)
    reasons = select()
    def get(k):
        fetch_chart(folder,k)
        path = folder/(k+".bms")
        if path.is_file() and hashlib.md5(path.read_bytes()).hexdigest()!=k:
            raise ValueError("hash mismatch "+k)
        return int(path.is_file())
    keys = sorted(reasons)
    with ThreadPoolExecutor(max_workers=4) as pool:
        verified = list(pool.map(get,keys))
    with (HERE/"results/sample.tsv").open("w") as f:
        f.write("md5\treason\tverified\n")
        for k,ok in zip(keys,verified):
            f.write(f"{k}\t{','.join(sorted(reasons[k]))}\t{ok}\n")
    print(sum(verified),"/",len(keys),"verified")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    run(parser.parse_args().folder)
