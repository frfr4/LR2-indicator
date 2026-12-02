"""Pair outliers with central charts and reuse previously verified BMS wherever possible."""
import argparse
import hashlib
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from audit import Data
from input_tables import HERE, R, write_rows
sys.path.insert(0,str(HERE.parents[1]/"v50"))
from collect import fetch_chart


def select(d):
    targets=np.flatnonzero(d.high&(abs(d.error)>100))
    possible=d.high & (abs(d.error)<=25)
    density=np.log1p(d.c.motion[:,22])
    pairs=[]
    for i in sorted(targets,key=lambda i:-abs(d.error[i])):
        choices=np.flatnonzero(possible & (d.c.split==d.c.split[i]) & (d.c.family!=d.c.family[i]))
        dist=abs(d.official[choices]-d.official[i])+4*abs(density[choices]-density[i])
        j=choices[np.argmin(dist)];possible[j]=False
        pairs.append((d.c.keys[i],d.c.keys[j]))
    return pairs


def collect(dirs,dest):
    dest.mkdir(exist_ok=True,parents=True)
    d=Data();pairs=select(d)
    previous={}
    for p in dirs:
        for chart in p.glob("*.bms"):
            if chart.stem in d.c.keys and hashlib.md5(chart.read_bytes()).hexdigest()==chart.stem:
                previous[chart.stem]=chart
    targets=sorted(set(previous)|{md for pair in pairs for md in pair})
    for md,p in previous.items():
        (dest/(md+".bms")).write_bytes(p.read_bytes())
    def fetch(md):
        p=dest/(md+".bms")
        if not p.exists():fetch_chart(dest,md)
        return p.exists() and hashlib.md5(p.read_bytes()).hexdigest()==md
    with ThreadPoolExecutor(max_workers=3) as pool:
        good=dict(zip(targets,pool.map(fetch,targets)))
    write_rows(R/"paired-charts.tsv",["outlier","control","outlier_verified","control_verified"],
               ((a,b,int(good[a]),int(good[b])) for a,b in pairs))
    write_rows(R/"native-cohort.tsv",["md5","archived","available"],
               ((md,int(md in previous),int(good[md])) for md in targets))
    print(len(targets),sum(good.values()))


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("dest",type=Path);p.add_argument("archives",nargs="+",type=Path)
    a=p.parse_args();collect(a.archives,a.dest)
