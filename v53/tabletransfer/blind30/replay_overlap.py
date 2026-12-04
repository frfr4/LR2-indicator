"""과거 두 후보의 고정 개발 마스크와 이번 원곡군 목록의 교집합을 집계한다."""
import argparse
import csv
import json
import os
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'fingering'))
from radar_s import panels, trainset


def counts(original_run, split_path):
    with (HERE / 'v53s.csv').open(encoding='utf-8-sig') as f:
        selected = {r['MD5'] for r in csv.DictReader(f)}
    with split_path.open() as f:
        family = {r['md5']:r['family'] for r in csv.DictReader(f, delimiter='\t')}
    os.chdir(original_run)
    with np.load('s_inputs.npz') as data:
        study, ids, solo, legacy, target = trainset(data)
        old_family, md, x = (data[k] for k in ('family', 'md', 'radar'))
        easy_dev = data['dev']
    held = np.isfinite(target) & ~legacy
    panel = panels(study)[0][ids]
    review = study.p[ids].any(1) | study.s[ids].any(1)
    blocked = held | solo[ids] | panel | review
    roles = easy_dev & (study.c.split[ids]=='development') & ~np.isin(old_family, old_family[blocked])
    grips = legacy & (x.argmax(1)==4)
    assert (sum(roles), sum(grips), sum(legacy), sum(held)) == (1418, 59, 808, 428)
    out = {}
    for name, mask in [('axisroles_dev', roles), ('chordstudy_price_fit', grips),
                       ('legacy_radar_dev', legacy), ('legacy_radar_evaluation', held),
                       ('original_timed', np.ones(len(md), bool))]:
        members = set(md[mask])
        known = {family[k] for k in members}
        out[name] = dict(original_charts=len(members), same_md5=len(members & selected),
                         same_family_including_same_md5=sum(family[k] in known for k in selected))
    return out


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('old_run', type=Path)
    p.add_argument('splits', type=Path)
    p.add_argument('destination', type=Path)
    a = p.parse_args()
    dest = a.destination.resolve()
    dest.write_text(json.dumps(counts(a.old_run.resolve(), a.splits.resolve()), indent=2)+'\n')
