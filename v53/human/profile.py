"""Explain per-action pressure at a selected skill using the committed reference table."""
import argparse
import csv
import hashlib
import subprocess
import tempfile
import sys
from pathlib import Path

import numpy as np

from study import Cohort
from demand import GROUPS, actions
from reference import GRADES, pressures

HERE = Path(__file__).resolve().parent
CHANNELS = {"busier_hand":1, "occupied_fingers":5, "fresh_keys":4, "same_finger_reuse":2,
            "grip_changes":3, "scratch_heads":6, "scratch_restrikes":7,
            "keys_during_scratch_hold":11, "scratch_and_keys":8}


def reference_for(path, features, gauge, device, grade):
    with path.open(encoding="utf8", newline="") as handle:
        rows = {r["feature"]: r["monotone_reference"] for r in csv.DictReader(handle)
                if (r["lamp"],r["scenario"],int(r["reference_skill"])) == (gauge,device,grade)}
    if set(rows) != set(features):
        raise ValueError("feature list or selected reference is incomplete")
    return np.array([float(rows[k]) if rows[k] else np.nan for k in features])


def interval(feature, motion, device):
    root = feature.rsplit("_", 1)[0]
    if root not in CHANNELS:
        return "", ""
    channel = CHANNELS[root]
    if channel == 8 and device == "platter":
        channel = 9
    start = motion[93+channel]
    return f"{start:.3f}", f"{start+4:.3f}"


def lookup_motions(c, md5):
    ids = c.keys if md5 is None else [md5.lower()]
    lookup = {md:i for i,md in enumerate(c.keys)}
    if any(md not in lookup for md in ids):
        raise ValueError("MD5 is absent from the preserved 6,238 charts")
    return ids, c.motion[[lookup[md] for md in ids]]


def new_chart(path, exporter):
    data = path.read_bytes()
    md = hashlib.md5(data).hexdigest()
    with tempfile.TemporaryDirectory() as work:
        temp = Path(work)
        (temp/(md+".bms")).write_bytes(data)
        (temp/"ids").write_text(md+"\n")
        subprocess.run([str(exporter.resolve()),str(temp/"ids"),str(temp),str(temp/"out")], check=True)
        row = (temp/"out").read_text().strip().split("\t")
    if len(row) != 366 or row[0] != md:
        raise ValueError("native exporter did not return the chart and 365 measurements")
    motion = np.array([row[1:]], dtype=float)
    if not np.isfinite(motion).all() or motion[0,19] <= 0:
        raise ValueError("no measurable 7-key onsets in source chart")
    return [md], motion


def explain(ids, motion, reference_path, skill, gauge, scenario, output):
    features, groups, keyboard, platter = actions(motion)
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(["md5","lamp","scenario","reference_skill","axis","pressure","limiting_action",
                     "measured","reference","action_busiest_4s_start_from_first_onset_s","action_busiest_4s_end_s"])
    for device, raw in (("keyboard",keyboard),("platter",platter)):
        if scenario != "both" and device != scenario:
            continue
        ref = reference_for(reference_path, features, gauge, device, skill)
        scores, limiting = pressures(raw, groups, ref)
        for i, md in enumerate(ids):
            for g, group in enumerate(GROUPS):
                v, j = scores[i,g], limiting[i,g]
                evidence = ["","","","",""]
                if j >= 0:
                    start, end = interval(features[j], motion[i], device)
                    evidence = [features[j], format(raw[i,j],".8g"), format(ref[j],".8g"),start,end]
                writer.writerow([md,gauge,device,skill,group,format(v,".6g") if np.isfinite(v) else "",
                                 *evidence])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference", type=Path, default=HERE/"results/motion-reference.csv")
    p.add_argument("--skill", type=int, choices=GRADES, required=True)
    p.add_argument("--lamp", choices=("easy","hard"), required=True)
    p.add_argument("--scenario", choices=("keyboard","platter","both"), default="both")
    source = p.add_mutually_exclusive_group()
    source.add_argument("--md5", help="show one preserved chart; omit to export the full corpus")
    source.add_argument("--bms", type=Path, help="measure a supplied 7-key BMS")
    p.add_argument("--exporter", type=Path, help="native v53/export53.cpp executable for --bms")
    args = p.parse_args()
    if bool(args.bms) != bool(args.exporter):
        p.error("--bms and --exporter are used together")
    ids, motion = new_chart(args.bms, args.exporter) if args.bms else lookup_motions(Cohort(), args.md5)
    explain(ids, motion, args.reference, args.skill, args.lamp, args.scenario, sys.stdout)
