"""개발에서 미리 고정한 EASY·HARD·쌍별 손실 후보를 기존 S와 같은 조건에서 평가한다."""
import argparse
import csv
import fcntl
import hashlib
import gzip
import json
import os
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'rounds'))
import common
from decision import compare
from evaluate_t import players, report
from unrated import evaluate as unrated

TRACKS = ('easy', 'hard', 'pairloss')
GROUPS = {
    'lamp_errors.tsv', 'uncertainty.tsv', 'worst.tsv', 'examples.tsv', 'neighbours.tsv',
    'players.tsv', 'pairs.tsv', 'unrated.tsv', 'unrated_gap.tsv', 'inversions.tsv'
}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def get_roster(path):
    raw = json.loads(path.read_text())
    if set(raw) == set(TRACKS):
        tracks = TRACKS
    elif set(raw) == {'easy_cost', 'hard_neutral', 'pair_residual', 'joint'}:
        tracks = ('easy_cost', 'hard_neutral', 'pair_residual', 'joint')
    else:
        raise ValueError('첫 세 계열 동결 명단 또는 후속 회복 비용·중립 피해·잔차 연구의 동결 명단이 필요하다')
    roster, files = {}, {}
    for track in tracks:
        item = raw[track]
        status = item['status']
        if status not in ('passed', 'diagnostic', 'rejected'):
            raise ValueError(f'개발 결정을 확인할 수 없음 {track}')
        source = Path(item['manifest']).resolve(strict=True)
        model = json.loads(source.read_text())
        for flag in ('eligible_for_heldout', 'dev_pass', 'gate', 'passed'):
            if isinstance(model.get(flag), bool) and model[flag] != (status == 'passed'):
                raise ValueError(f'개발 판정과 평가 명단이 다름 {track}')
        rec = {'status': status, 'manifest_sha256': digest(source)}
        if status != 'rejected':
            file = Path(item['predictions']).resolve(strict=True)
            rec['predictions_sha256'] = digest(file)
            for field in ('predictions_sha256', 'prediction_sha256', 'predictions_sha'):
                if field in model and model[field] != rec['predictions_sha256']:
                    raise ValueError(f'동결 모델의 예측 해시와 불일치 {track}')
            files[track] = file
        roster[track] = rec
    return roster, files


def chart_rows(path, ids):
    with path.open() as stream:
        reader = csv.DictReader(stream, delimiter='\t')
        fields = tuple(reader.fieldnames or ())
        if fields not in (('md5','candidate_easy','candidate_hard'), ('md5','EASY','HARD')):
            raise ValueError(f'예측 열은 md5, candidate_easy, candidate_hard 순서여야 함 {path}')
        result = {}
        for row in reader:
            key = row['md5']
            if key in result or None in row:
                raise ValueError(f'중복 식별자 또는 잘못된 열 수 {key}')
            result[key] = [float(row[col]) for col in fields[1:]]
    if set(ids) != result.keys():
        raise ValueError('카탈로그 타건 시각 식별자 집합 불일치')
    matrix = np.asarray([result[k] for k in ids])
    if not np.isfinite(matrix).all():
        raise ValueError('유한하지 않은 예상 난이도')
    return matrix


def display(z):
    # 게임의 std::round와 같은 부호 있는 백분위 반올림.
    return np.copysign(np.floor(abs(z)*100 + .5), z)/100


def coverage(d, s, candidate, spread):
    held = ~d['dev']
    hi_spread = spread >= np.quantile(spread[d['dev']], .75)
    with gzip.open(HERE.parent/'cadence/results/all.tsv.gz', 'rt') as stream:
        tiers = {r['md5']:float(r['oj'] or -1) for r in csv.DictReader(stream, delimiter='\t')}
    oj = np.asarray([tiers[k] for k in d['md']])
    rows = []
    for j, lamp in enumerate(('EASY','HARD')):
        truth = d['Y'][:,j]
        valid = np.isfinite(truth)
        target = np.zeros(len(truth), dtype=int)
        target[valid] = np.rint(100*truth[valid]).astype(int)
        groups = [('all', np.ones(len(truth), bool)), ('below1', target<100),
                  ('1to3', (target>=100)&(target<400)), ('4to14', (target>=400)&(target<1500)),
                  ('15to23', (target>=1500)&(target<2400)), ('below25', target<2500),
                  ('25to28', (target>=2500)&(target<=2800)), ('above26', target>2600),
                  ('above28', target>2800), ('high_layout_spread', hi_spread)]
        groups += [(f'OJ{tier}', oj==tier) for tier in (6,7,8)]
        for group, mask in groups:
            take = held & valid & mask
            eligible = take & (target<=2800)
            row = [lamp, group, int((held & mask).sum()) if group.startswith('OJ') else 'NA',
                   int(take.sum()), int(eligible.sum())]
            for m in (s, candidate):
                err = np.abs(np.rint(100*m[:,j]).astype(int)-target)
                match = int(np.sum(eligible & (err < np.where(target<2500, 30, 20))))
                row += [round(float(err[take].mean())/100, 5) if take.any() else 'NA',
                        match if eligible.any() else 'NA']
            rows.append(row)
    common.save('coverage.tsv', ['lamp','group','held_in_oj_tier','public_n','strict_eligible',
                                 'S_mae','S_match','candidate_mae','candidate_match'], rows)


def recovery_neighbours(d, s, candidate):
    # 이전 작업에서 타건 순서와 실제/기본 TOTAL 요구량으로 고정한 주변 원곡군.
    index = {k:i for i,k in enumerate(d['md'])}
    with (HERE.parent/'endingstudy/results/case_neighbours.tsv').open() as stream:
        rows = []
        for r in csv.DictReader(stream, delimiter='\t'):
            i = index[r['md5']]
            assert not d['dev'][i] and float(r['reference_easy']) == d['Y'][i,0]
            rows.append([r['anchor'],r['md5'],r['title'],r['distance'],d['Y'][i,0],
                         s[i,0],candidate[i,0],s[i,1],candidate[i,1]])
    common.save('recovery_neighbours.tsv',
                ['anchor','md5','title','distance','reference_easy','S_easy','candidate_easy',
                 'S_hard','candidate_hard'], rows)


def compare_one(out, name, d, s, candidate, spread, metadata):
    common.OUT = out/name
    common.OUT.mkdir(parents=True, exist_ok=True)
    common.dump(common.OUT/'frozen.json', {'id': name, **metadata})

    def save_table(filename, header, rows):
        if filename in GROUPS:
            if filename == 'inversions.tsv':
                # 개발 전체 재적합값을 분할 외 검증으로 해석하지 않는다.
                rows = [r for r in rows if int(r[2]) == 0]
            common.save(filename, header, rows)

    report(d, s, candidate, spread, 'candidate', save_table)
    players(d, s, candidate, spread, 'candidate', save_table)
    unrated(d, s, candidate, 'candidate', save_table)
    coverage(d, s, candidate, spread)
    recovery_neighbours(d, s, candidate)
    checks = compare(common.OUT, 'candidate')
    return {'candidate': name, 'development_passed': metadata['development_passed'],
            'seven_measure_keep': checks['keep'], 'larger_errors': checks['larger_errors'],
            'comparison': checks['comparison'],
            'held_inversions_S': int(np.sum(~d['dev'] & (s[:,0]>s[:,1]))),
            'held_inversions_candidate': int(np.sum(~d['dev'] & (candidate[:,0]>candidate[:,1])))}


def evaluate(run, specification, out):
    roster, files = get_roster(specification)
    os.chdir(run)
    out.mkdir(parents=True, exist_ok=True)
    # 최초에 저장한 명단과 다른 모델을 같은 평가의 후속 후보로 교체하지 않는다.
    registration = out/'roster.json'
    proof = json.dumps(roster, ensure_ascii=False, sort_keys=True, indent=2)+'\n'
    if registration.exists():
        if registration.read_text() != proof:
            raise ValueError('이미 고정한 평가 명단과 입력이 다름')
    else:
        common.atomic(registration, proof.encode())
    d = common.load()
    assert d['dev'].sum() == 2027 and (~d['dev']).sum() == 808
    assert len(set(d['family'][~d['dev']])) == 531
    assert not set(d['family'][d['dev']]) & set(d['family'][~d['dev']])
    assert np.array_equal(d['md'], np.loadtxt('native_s.tsv', usecols=0, dtype=str))
    native = np.loadtxt('native_s.tsv', usecols=(1,2))
    s = display(native)
    base = common.read_table(HERE.parent/'fingering/results/charts-v53s.tsv.gz')[d['T']]
    assert np.array_equal(base[:,0], d['md']) and np.array_equal(base[:,13:11:-1].astype(float),s)
    models = {}
    for track, file in files.items():
        z = chart_rows(file, d['md'])
        if track in ('easy','easy_cost','hard','hard_neutral'):
            unaltered = 1 if track in ('easy','easy_cost') else 0
            if not np.array_equal(display(z)[:,unaltered], s[:,unaltered]):
                raise ValueError(f'단일 게이지 연구에서 다른 게이지까지 변경 {track}')
        models[track] = display(z)
    if all(roster.get(k, {}).get('status')=='passed' for k in ('easy','hard')):
        models['easy_hard'] = np.column_stack((models['easy'][:,0],models['hard'][:,1]))
    h = d['hand'][:,:,:,1,8]
    spread = (np.ptp(h, axis=1)/h.mean(1)).mean(1)
    decisions = []
    for name, values in models.items():
        tracks = ('easy','hard') if name=='easy_hard' else (name,)
        meta = {'development_passed': all(roster[k]['status']=='passed' for k in tracks),
                'tracks': {k:roster[k] for k in tracks}}
        decisions.append(compare_one(out, name, d, s, values, spread, meta))
    common.dump(out/'decisions.json', decisions)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('roster', type=Path, help='동결 모델과 예측 경로, 개발 결정을 적은 명단 JSON')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with (output/'.evaluation.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        evaluate(args.run.resolve(), args.roster.resolve(), output)
