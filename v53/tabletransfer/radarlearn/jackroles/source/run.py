"""원본 MD5와 S 점수만으로 동결 후보를 계산한다. 보호 표식 파일은 사용하지 않는다."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'jackruns'))
from extract import input_paths

AXES=('NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOF-LAN')


def read(p):
    with p.open() as f:
        return list(csv.DictReader(f,delimiter='\t'))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def save(p,rows):
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0],delimiter='\t',lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def calc(exe, paths):
    for k,p in paths.items():
        if hashlib.md5(p.read_bytes()).hexdigest()!=k:
            raise ValueError(k)
    out=subprocess.check_output([exe],input=''.join(str(p)+'\n' for p in paths.values()),text=True)
    rows=list(csv.DictReader(io.StringIO(out),delimiter='\t'))
    assert [r['md5'] for r in rows]==list(paths)
    return rows


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('private',type=Path)
    args=ap.parse_args()
    p=args.private.resolve()
    work=p/'jackroles-20261204'
    out=work/'source'
    exe=out/'measure'
    files=[HERE/'measure.cpp',HERE/'protocol.md',HERE/'run.py',HERE.parent/'roles.hpp',
           HERE.parents[1]/'jackruns/runs.hpp',HERE.parents[1]/'jackruns/read.hpp',exe]
    fingerprint={f.name:sha(f) for f in files}
    cache=out/'chunks'/hashlib.sha256(json.dumps(fingerprint,sort_keys=True).encode()).hexdigest()
    cache.mkdir(parents=True,exist_ok=True)
    paths=input_paths(p)
    base_files=[p/'tabletransfer/native.tsv',p/'radarlearn-20261204/data/external/native.tsv']
    baseline={r['md5']:r for f in base_files for r in read(f)}
    raw_file=work/'baseline/raw-s.tsv'
    tech={r['md5']:float(r['tech_raw']) for r in read(raw_file)}
    assert set(paths)==set(baseline)==set(tech)
    ordered=sorted(paths)
    observed=[]
    for i in range(0,len(ordered),100):
        part=cache/f'{i:05}.tsv'
        ids=ordered[i:i+100]
        if not part.exists():
            data=calc(exe,{k:paths[k] for k in ids})
            tmp=part.with_suffix('.tmp')
            save(tmp,data);tmp.replace(part)
        rows=read(part)
        assert [r['md5'] for r in rows]==ids
        observed.extend(rows)
    candidate=[]
    declines=equal=0
    for r in observed:
        k=r['md5']
        v={a:float(baseline[k]['axis_'+a.lower().replace('-','')]) for a in AXES}
        v['TECH']=tech[k]+float(r['short_cost'])
        v['JACK'],v['CHORD']=map(float,(r['jack'],r['chord']))
        candidate.append(dict(md5=k,**v))
        low,mid,high=map(float,(r['jack98'],r['jack'],r['jack102']))
        declines+=int(low>mid)+int(mid>high)
        equal+=int(low==mid)+int(mid==high)
    for name,arr in [('predictions.tsv',candidate),('costs.tsv',observed)]:
        target=out/name;tmp=target.with_suffix('.tmp');save(tmp,arr)
        if target.exists() and sha(target)!=sha(tmp):
            raise ValueError(str(target)+' 동결 이후 값 변경')
        tmp.replace(target)
    s=subprocess.check_output([exe,'--units'],text=True).split()
    record=dict(source=fingerprint,input_sha256={k.name+'_'+str(i):sha(k) for i,k in enumerate([*base_files,raw_file])},
                rows=len(candidate),models=1,fits=0,
                native_reference_cost_per_hz={'JACK':float(s[0]),'CHORD':float(s[1])},
                predictions_sha256=sha(out/'predictions.tsv'),costs_sha256=sha(out/'costs.tsv'),
                acceleration={'orders':1,'raw_comparisons':len(candidate)*2,'declines':declines,'ties':equal})
    text=json.dumps(record,ensure_ascii=False,indent=2)+'\n'
    target=out/'frozen.json'
    if target.exists() and target.read_text()!=text:
        raise ValueError('기존 동결 지문과 불일치')
    target.write_text(text)
    print(text)


if __name__=='__main__':
    main()
