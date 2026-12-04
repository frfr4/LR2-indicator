"""타건 시계를 재사용해 변속 정보가 실제 제품 계산의 어느 경로에 반영되는지 확인한다."""
import argparse
import csv
import hashlib
import io
import json
import re
import statistics
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'validation'))
from cohorts import cohorts, table


def sign_counts(values):
    return {
        '증가': sum(v > 1e-8 for v in values),
        '불변': sum(abs(v) <= 1e-8 for v in values),
        '감소': sum(v < -1e-8 for v in values),
        '중앙': statistics.median(values),
        '최소': min(values),
        '최대': max(values),
    }


def run(private, exe):
    order = re.findall(r'md5=([0-9a-f]{32})', (HERE.parents[1] / '게이지비교.md').read_text())
    if len(order) != 6 or len(set(order)) != 6:
        raise ValueError('제시 순서 오류')
    md, fit, families, _, _ = cohorts(private)
    native = {r['md5']: r for r in table(private / 'tabletransfer/native.tsv')}
    ids = dict(zip(md, families, strict=True))
    excluded = set(families[~fit]) | {ids[k] for k in order}
    related = {r['md5']: r['family'] for r in table(private / 'radarlearn-20261204/data/external/old-crosswalk.tsv')}
    blind = re.findall(r'md5=([0-9a-f]{32})', (HERE.parents[2] / 'blind30/blind.csv').read_text(encoding='utf-8-sig'))
    old_blind = {related[k] for k in blind if k in related}
    excluded.update(ids[k] for k in ids if related.get(k) in old_blind)
    eligible = sorted(md[fit], key=lambda k: hashlib.sha256(('change-input-v1/'+k).encode()).digest())
    groups = {'SOF-LAN 표시 양수': [], 'SOF-LAN 표시 0': []}
    for key in eligible:
        if ids[key] in excluded or float(native[key]['gauge_easy_available']) != 1:
            continue
        axis = float(native[key]['axis_soflan'])
        group = groups['SOF-LAN 표시 양수' if axis > 0 else 'SOF-LAN 표시 0']
        if len(group) < 48:
            group.append(str(key))
            excluded.add(ids[key])
    keys = order + sum(groups.values(), [])
    paths = []
    for key in keys:
        for folder in ('tabletransfer/charts','identifiability-sources/charts'):
            path = private / folder / (key + '.bms')
            if path.is_file():
                break
        if hashlib.md5(path.read_bytes()).hexdigest() != key:
            raise ValueError('채보 MD5 불일치')
        paths.append(str(path.resolve()))
    raw = subprocess.run([exe], input='\n'.join(paths)+'\n', check=True, text=True,
                         capture_output=True).stdout
    rows = list(csv.DictReader(io.StringIO(raw), delimiter='\t'))
    if [r['md5'] for r in rows] != keys:
        raise ValueError('C++ 차분 순서 오류')
    result = {}
    for r in rows:
        key = r['md5']
        data = {k: float(v) for k,v in r.items() if k != 'md5'}
        for field, ref in [('easy','s_easy'), ('hard','s_hard'), ('soflan','axis_soflan')]:
            if abs(data[field] - float(native[key][ref])) > 1e-6:
                raise ValueError(f'동결 S와 불일치 {key}/{ref}')
            if data['commands'] == 0 and data[field] != data['muted_'+field]:
                raise ValueError('변경 목록이 비어 있는 원본의 재생 불일치')
        result[key] = data
    def dif(key, field, prefix='muted_'):
        return result[key][field] - result[key][prefix+field]
    summary = {'개발대조': {}, '제시쌍': []}
    for name, group in groups.items():
        summary['개발대조'][name] = {
            '원곡':len(group),
            '변경목록빈원본':sum(result[k]['commands']==0 for k in group),
            **{field:sign_counts([dif(k,field) for k in group]) for field in ('soflan','easy','hard')},
        }
    for i,k in enumerate(order):
        row = result[k]
        summary['제시쌍'].append({
            '표기':f'{i//2+1}{"AB"[i%2]}',
            '변경명령':int(row['commands']), '원본SOF-LAN':row['soflan'],
            '제거SOF-LAN':row['muted_soflan'],
            '원본빼기제거':{g:dif(k,g) for g in ('easy','hard')},
            '단일입력만대체한차이':{g:dif(k,g,'scalar_') for g in ('easy','hard')},
        })
    dest = private / 'gauge-blind-pairs-20261204'
    dest.mkdir(exist_ok=True)
    for name, content in [('change-input.tsv',raw),('change-summary.json',json.dumps(summary,ensure_ascii=False,indent=2)+'\n')]:
        path = dest / name
        if path.exists() and path.read_text() != content:
            raise ValueError(f'이전 계산과 다름 {path}')
        if not path.exists():
            path.write_text(content)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('private',type=Path)
    parser.add_argument('exe',type=Path)
    args = parser.parse_args()
    run(args.private.resolve(), args.exe.resolve())
