"""7키 BMS의 외부 Delta System 교사값을 훈련·선택 원곡에서만 얻는다."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess

HERE=Path(__file__).resolve().parent
REV="e89673cd1751283a09f853f7f708344f4239fd4a"
TABLE_HEADER=["md5","complex","power","rhythm","scratch","holding","gimmick"]
def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def run(private):
    data=private/'radarlearn-20261204/data'
    out=private/'radarlearn-20261204/delta'
    native=private/'tabletransfer/native.tsv'
    with (data/'charts.tsv').open() as f:
        allowed={r['md5'] for r in csv.DictReader(f,delimiter='\t') if r['role'] in ('train','select')}
    with native.open() as f:
        counts={r['md5']:int(float(r['motion_heads'])) for r in csv.DictReader(f,delimiter='\t') if r['md5'] in allowed}
    assert len(counts)==len(allowed) and len(allowed)>1000
    hashes={k:sha(v) for k,v in {'split':data/'charts.tsv','native':native,'driver':Path(__file__),
             'java':HERE/'Teach.java','source':out/'source.tar.gz','json':out/'json.jar'}.items()}
    if hashes['source']!='b24745d4451d21ce6308db56caaeb5ea976d0bcef9e01a189ea0bb184791239c':
        raise ValueError("외부 구현 버전이 다릅니다")
    key=hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
    dirs=[private/'tabletransfer/charts',private/'identifiability-sources/charts',private/'identifiability-sources/external']
    with sqlite3.connect(out/(key+'.sqlite')) as db:
        db.execute('create table if not exists done(md text primary key,line text not null)')
        seen={m for m, in db.execute('select md from done')}
        todo=sorted(allowed-seen)
        for i in range(0,len(todo),96):
            args=[];skips=[]
            for md in todo[i:i+96]:
                p=next((base/(md+'.bms') for base in dirs if (base/(md+'.bms')).is_file()),None)
                if p is None: raise FileNotFoundError(md)
                blob=p.read_bytes()
                if hashlib.md5(blob).hexdigest()!=md:raise ValueError('원본 식별 불일치')
                if re.search(br'^\s*#(?:RANDOM|SETRANDOM|IF|SWITCH|SETSWITCH)\b',blob,re.I|re.M):
                    skips.append((md,md+'\tbranch'));continue
                args.append(f"{md}\t{p}\t{counts[md]}")
            cmd=['java','-XX:ActiveProcessorCount=1','-Xmx600m','-cp',str(out/'classes')+':'+str(out/'json.jar'),'Teach']
            proc=subprocess.run(cmd,input='\n'.join(args)+'\n',text=True,capture_output=True,timeout=240,check=True) if args else None
            lines=(proc.stdout.splitlines() if proc else [])
            if [r.split('\t')[0] for r in lines]!=[a.split('\t')[0] for a in args]:raise ValueError('교사 출력 행 오류')
            with db:db.executemany('insert into done values(?,?)',[(line.split('\t')[0],line) for line in lines]+skips)
            print(len(seen)+min(i+96,len(todo)),len(allowed),flush=True)
        all_rows=[l for l, in db.execute('select line from done order by md')]
    rows=[r for r in all_rows if len(r.split('\t'))==7]
    skip={}
    for r in all_rows:
        fields=r.split('\t')
        if len(fields)==2:skip[fields[1]]=skip.get(fields[1],0)+1
    (out/'teacher.tsv').write_text('\t'.join(TABLE_HEADER)+'\n'+'\n'.join(rows)+'\n')
    (out/'teacher.json').write_text(json.dumps({'revision':REV,'inputs':hashes,'allowed':len(allowed),'parsed':len(rows),
          'skip':skip,'sha256':sha(out/'teacher.tsv')},indent=2)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path)
    run(p.parse_args().private)
