"""고정 가격을 원본 BMS에 재생하고 과거 공개된 S 8축과 대조한다."""
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
V53 = HERE.parents[1]
AXES = ('NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOF-LAN')
FROZEN = {
    'axisroles/result.json':'39d9ed77f9dc1c0eb5a93a869f369a3a3347f2f75372f14d24941e8066cda80e',
    'axisroles/roles.hpp':'0278807dd4d121af885f32eb409d5fdb20b2e2eaf3d9788f635fe94fa3c48f8c',
    'chordstudy/result.json':'dee20c49c7f2d73aa7f3aaaf597a849a128211db21c222b5028e179cc22fb06a',
    'chordstudy/regrip.hpp':'33642a40aef7a732b7a7ba42a51322707eb109e628487f059c867306ae16a228',
    'tabletransfer/blind30/v53s.csv':'ef9130a65d8db49a4cf952e274ee5bd89a8a8bc4a89efee4545ae07f978ecb70',
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(charts, exe, destination):
    destination.mkdir(parents=True, exist_ok=True)
    for name, expected in FROZEN.items():
        if sha(V53/name) != expected:
            raise ValueError(f'동결 소스가 달라짐 {name}')
    with (HERE/'v53s.csv').open(encoding='utf-8-sig') as f:
        key = list(csv.DictReader(f))
    if len(key) != 30 or len({r['MD5'] for r in key}) != 30:
        raise ValueError('추출 목록을 확인할 수 없음')
    paths, bms_sha = [], {}
    for row in key:
        md5 = row['MD5']
        path = charts/(md5+'.bms')
        payload = path.read_bytes()
        if hashlib.md5(payload).hexdigest() != md5:
            raise ValueError(f'원본 불일치 {md5}')
        bms_sha[md5] = hashlib.sha256(payload).hexdigest()
        paths.append(str(path.resolve()))
    regrip = json.loads((V53/'chordstudy/result.json').read_bytes())['full_prices']
    role = json.loads((V53/'axisroles/result.json').read_bytes())['frozen']
    params = role['choice']['p']
    prices = [*regrip, params['moment'],params['power'],*role['prices']]
    result = subprocess.check_output([exe.resolve(), *map(str,prices)], text=True, input='\n'.join(paths)+'\n')
    output = {name: [] for name in ('v53s','chordstudy','axisroles')}
    raw_changes = []
    changes = {}
    for label, line in zip(key,result.splitlines(),strict=True):
        md5, *fields = line.split('\t')
        values = list(map(float,fields))
        if md5 != label['MD5'] or len(values) != 24 or not all(map(math.isfinite,values)):
            raise ValueError(f'잘못된 계산 결과 {md5}')
        chunks = [values[i:i+8] for i in (0,8,16)]
        if chunks[0] != [float(label[axis]) for axis in AXES]:
            raise ValueError(f'제품 S 8축과 공개 표 불일치 {md5}')
        raw_changes.append([md5, fields[8+4], fields[16+3], fields[16+4]])
        for name, v in zip(output, chunks, strict=True):
            output[name].append([md5,*[f'{x:.2f}' for x in v]])
    for name, rows in output.items():
        if name != 'v53s':
            base = output['v53s']
            changes[name] = dict(
                changed_by_axis={a:sum(row[i]!=s[i] for row,s in zip(rows,base))
                                 for i,a in enumerate(AXES,1)},
                changed_top_eight=sum(leads(row)!=leads(s) for row,s in zip(rows,base)))
        write(destination/(name+'.tsv'), ['md5', *AXES], rows)
    write(destination/'raw_changed_axes.tsv', ['md5','chordstudy_CHORD','axisroles_JACK','axisroles_CHORD'], raw_changes)
    manifest = dict(charts=len(paths), exact_product_cells=8*len(paths), model_changes=changes,
                    chord_prices=regrip, role_prices=role['prices'], role_moment=params['moment'],
                    role_power=params['power'], input_sha256=bms_sha, frozen_sha256=FROZEN,
                    replay_sha256=sha(HERE/'replay.cpp'), executable_sha256=sha(exe),
                    output_sha256={name:sha(destination/(name+'.tsv')) for name in (*output,'raw_changed_axes')})
    (destination/'replay-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(changes))


def leads(row):
    values = list(map(float,row[1:]))
    return {i for i,v in enumerate(values) if v==max(values)}


def write(path, header, rows):
    buffer = io.StringIO()
    csv.writer(buffer, delimiter='\t', lineterminator='\n').writerows([header,*rows])
    tmp = path.with_suffix('.tmp')
    tmp.write_text(buffer.getvalue())
    tmp.replace(path)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('charts', type=Path)
    p.add_argument('executable', type=Path)
    p.add_argument('destination', type=Path)
    a = p.parse_args()
    main(a.charts,a.executable,a.destination)
