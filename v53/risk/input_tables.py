"""Recover original gauge measurements by chart hash, keeping neutral-scratch measurements separate."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"human"))
sys.path.insert(0,str(HERE.parent/"research"))
from cohort import Cohort
from observed import observations
from player_check import checked, official_entries

RANK_SHA = "5c4214b2bb3f5e66256aafeb9b7e068e2a1ff13a3e610183f49c489d23c33173"
GAUGE = """easy_capacity hard_capacity easy_phase_spread hard_phase_spread easy_tail_relief hard_tail_relief easy_vs_default hard_vs_default peak_rate tail_rate recovery_heads easy_peak_burst_final hard_peak_burst_min easy_late_burst_final easy_early_burst_final easy_repay_four hard_poor_budget easy_perfect_end easy_gain_per_head hard_poor_loss great_ms good_ms gauge_flags ending_spike ending_loss ending_contrast ending_start_s""".split()
COLUMNS = ["heads","total","default_total","hard_poor_damage","judge_rank",*GAUGE]
R = HERE/"results"


def write_rows(path, header, rows):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer,delimiter="\t",lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    data = buffer.getvalue().encode()
    path.write_bytes(gzip.compress(data,mtime=0) if path.suffix==".gz" else data)


def read_rows(path):
    op = gzip.open if path.suffix==".gz" else open
    with op(path,"rt",encoding="utf8",newline="") as handle:
        return list(csv.DictReader(handle,delimiter="\t"))


def build(folder, ranking, archive, entries, out):
    c = Cohort()
    features = {}
    for p in sorted(folder.glob("v52-*.tsv")):
        for line in p.read_text().splitlines():
            md, *v = line.split("\t")
            if len(v)!=297 or md in features:raise ValueError((p,md,len(v)))
            features[md]=[v[i] for i in (30,34,35,36,37,*range(265,292))]
    if set(features)!=set(c.keys):raise ValueError("incomplete original gauge measurements")
    ranking_rows = csv.DictReader(io.TextIOWrapper(io.BytesIO(checked(ranking,RANK_SHA)),encoding="utf-8-sig"))
    history = {}
    for row in ranking_rows:
        key = row["md5"]
        if key in features:
            if key in history:raise ValueError("duplicate public ranking MD5 "+key)
            history[key] = [int(row[k]) for k in ("players_count","play_count","players_clear_count","players_hard_count")]
    official=official_entries(entries)
    u,j,lamp=observations(archive,c)
    # Count each player at most once for an item. Don't equate attempts and headcount.
    pairs=j.astype(np.int64)*(int(u.max())+1)+u
    if len(np.unique(pairs))!=len(pairs):raise ValueError("more than one best lamp for a player/chart")
    counts=np.bincount(j,minlength=len(c.keys))
    hard=np.bincount(j,weights=lamp>=4,minlength=len(c.keys)).astype(int)
    easy=np.bincount(j,weights=lamp>=2,minlength=len(c.keys)).astype(int)
    out.mkdir(exist_ok=True,parents=True)
    write_rows(out/"chart-inputs.tsv.gz",["md5",*COLUMNS],([k,*features[k]] for k in c.keys))
    def meta(i,k):
        entry=official.get(k,{})
        t=entry.get("difficultyTableLevels",{})
        star=entry.get("clearDifficultyStarRatings",{})
        return [k,*history.get(k,[""]*4),counts[i],easy[i],hard[i],t.get("overjoy",""),
                *(star.get(g) if star.get(g) is not None else "" for g in ("easy","hard"))]
    write_rows(out/"chart-support.tsv.gz",["md5","public_players","public_plays","public_cleared","public_hard_only",
               "observed_players","observed_at_least_easy","observed_at_least_hard","oj","walkure_easy","walkure_hard"],
               (meta(i,k) for i,k in enumerate(c.keys)))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("folder","ranking","archive","entries","out"):p.add_argument(arg,type=Path)
    args=p.parse_args();build(**vars(args))
