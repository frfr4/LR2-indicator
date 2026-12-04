"""기존 S의 개발 곡군 외 예측과 808개 고정 카탈로그 예측을 별도로 검산한다."""
import argparse
import csv
import os
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'rounds'))
from batch import BASE_BLEND, Trial, combine, cross, init, reference
from common import load, metric, METRICS, read_table


def verify(run):
    os.chdir(run)
    d = load()
    dev = d['dev']
    held = ~dev
    assert (dev.sum(), held.sum()) == (2027, 808)
    assert not set(d['family'][dev]).intersection(d['family'][held])
    catalog = read_table(HERE.parent / 'fingering/results/charts-v53s.tsv.gz')[d['T']]
    assert np.array_equal(catalog[:, 0], d['md'])
    assert np.array_equal(np.loadtxt('native_s.tsv', usecols=0, dtype=str), d['md'])
    raw = np.loadtxt('native_s.tsv', usecols=(1, 2))
    native = np.copysign(np.floor(np.abs(raw)*100 + .5), raw)/100
    assert np.array_equal(native, catalog[:, 13:11:-1].astype(float))
    hold_metrics = metric(native[held], d['Y'][held])
    # init()은 개발 밖의 정답을 NaN으로 만든다. 각 검증 곡군의 지력과 보조값도
    # 해당 fold를 제외한 기준곡에서 산출한 기존 입력만 사용한다.
    X = init(d)
    assert np.isnan(d['Y'][held]).all()
    use = dev & np.isfinite(d['Y'][:, 0])
    pred = combine(cross(d, X, Trial(), 0), d['m'], reference(d, 0), BASE_BLEND)
    cv_metrics = metric(pred, d['Y'][use])
    with (HERE.parent/'rounds/results/trials.tsv').open() as stream:
        anchor = next(csv.DictReader(stream, delimiter='\t'))
    assert anchor['id'] == 'S'
    assert np.array_equal(cv_metrics, [float(anchor[k]) for k in METRICS])
    return [['개발_원곡군_5분할', *cv_metrics], ['반복사용_적합제외', *hold_metrics]]


if __name__ == '__main__':
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument('run', type=Path, help='재현을 완료한 비공개 계산 폴더')
    rows = verify(cmd.parse_args().run)
    out = csv.writer(sys.stdout, delimiter='\t', lineterminator='\n')
    out.writerows([['집단', *METRICS], *rows])
