"""확정한 TECH 가격을 새 무라벨 BMS에 적용해 S와 같이 저장한다."""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
from measure import FIELDS, HERE, table, sha

AXES=('NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOF-LAN')


def apply(manifest, native_probe, motion_probe, dest):
    selected=json.loads((HERE/'frozen.json').read_text())['selected']
    paths={}
    for r in table(manifest):
        md=r['md5'];chart=manifest.parent/r['bms']
        if md in paths or hashlib.md5(chart.read_bytes()).hexdigest()!=md:raise ValueError('중복 또는 MD5 불일치')
        paths[md]=chart.resolve()
    dest.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        work=Path(work)
        inputs=[]
        for md,chart in sorted(paths.items()):
            if chart.stem!=md:
                # C++의 분기 시드는 원본 MD5에서 구한다.
                alias=work/(md+'.bms');alias.write_bytes(chart.read_bytes());chart=alias
            inputs.append(str(chart))
        text=''.join(p+'\n' for p in inputs)
        native_text=subprocess.check_output([native_probe],input=text,text=True)
        native=list(csv.DictReader(io.StringIO(native_text),delimiter='\t'))
        motion=subprocess.check_output([motion_probe],input=text,text=True)
        features=list(csv.DictReader(io.StringIO(motion),fieldnames=['md5',*FIELDS],delimiter='\t'))
        assert sorted(paths)==[r['md5'] for r in native]==[r['md5'] for r in features]
        prices=selected['coefficients'];costs=selected['features'][1:]
        exe=work/'price'
        subprocess.run(['c++','-std=c++17','-O2',str(HERE/'price.cpp'),'-o',str(exe)],check=True)
        data=''.join(' '.join([r['md5'],r['axis_tech'],*[g[k] for k in costs]])+'\n' for r,g in zip(native,features))
        lines=subprocess.check_output([exe,*map(str,prices)],input=data,text=True).splitlines()
        score={k:float(v) for k,v in csv.reader(lines,delimiter='\t')}
        assert set(score)==set(paths)
        (dest/'native.tsv').write_text(native_text)
        predicted=dest/'predictions.tsv'
        with predicted.open('w') as f:
            print('md5',*AXES,sep='\t',file=f)
            for r in native:
                print(r['md5'],*[format(score[r['md5']],'.17g') if a=='TECH' else r['axis_'+a.lower().replace('-','')] for a in AXES],sep='\t',file=f)
        print('동결 C++ 새 원본',len(score),'S SHA',sha(dest/'native.tsv'),'TECH SHA',sha(predicted))


if __name__=='__main__':
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    for field in ('manifest','native_probe','motion_probe','dest'):p.add_argument(field,type=Path)
    a=p.parse_args();apply(**{k:v.resolve() for k,v in vars(a).items()})
