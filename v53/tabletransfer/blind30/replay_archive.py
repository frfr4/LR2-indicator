"""예전 마이크로초 시계로 동결 후보를 산출해 겹치는 차분의 새 원본 재생과 비교한다."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import subprocess

import numpy as np

V53 = Path(__file__).resolve().parents[2]


def compare(private, destination):
    frozen = json.loads((V53/'axisroles/result.json').read_bytes())['frozen']
    params = frozen['choice']['p']
    role = private/'axisroles'
    with np.load(role/'runs'/frozen['source_input_digest']/'motion.npz') as d:
        md = d['md']
        work = d['work'][:,1]
    all_grips = np.loadtxt(private/'chordstudy/work.tsv', dtype=str)
    if not np.array_equal(md, all_grips[:,0]):
        raise ValueError('두 과거 동작 입력의 MD5가 다름')
    grip = all_grips[:,1:].astype(float).reshape(-1,3,12,2)[:,1].mean(1)
    with gzip.open(V53/'rounds/results/speed_input.tsv.gz','rt') as f:
        saved = [r.split() for r in f]
    if not np.array_equal(md, [r[0] for r in saved]):
        raise ValueError('기존 배속 입력의 MD5가 다름')
    source = ''.join(' '.join(row[3:5])+'\n' for row in saved)
    raw = subprocess.check_output([role/'probe','scale'], input=source, text=True)
    base = np.array([row.split() for row in raw.splitlines()], float)
    g_prices = np.array(json.loads((V53/'chordstudy/result.json').read_bytes())['full_prices'])
    chord = np.hypot(base[:,1],np.linalg.norm(grip*g_prices,axis=1))
    work = np.mean(work**params['moment'],axis=1)**(params['power']/params['moment'])
    cost = work*np.asarray(frozen['prices'])/10.**params['power']
    old = np.column_stack((chord,base[:,0]+cost[:,:2].sum(1),base[:,1]+cost[:,2:].sum(1)))
    values = {k:r for k,r in zip(md,old)}
    with (destination/'raw_changed_axes.tsv').open() as f:
        actual = list(csv.reader(f,delimiter='\t'))[1:]
    pairs = [(values[r[0]],np.array(r[1:],float)) for r in actual if r[0] in values]
    before,now = np.asarray(pairs).transpose(1,0,2)
    result = dict(overlapping_md5=len(pairs), axis_order=['chordstudy_CHORD','axisroles_JACK','axisroles_CHORD'],
                  identical_display=(np.round(before,2)==np.round(now,2)).sum(0).tolist(),
                  max_raw_difference=abs(before-now).max(0).tolist())
    (destination/'archive-parity.json').write_text(json.dumps(result, indent=2)+'\n')
    print(result)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path)
    p.add_argument('destination',type=Path)
    args = p.parse_args()
    compare(args.private,args.destination)
