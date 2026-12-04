"""새 SP7 원본의 중립 S 피처와 봉인한 약한 표식을 서로 다른 파일에 쓴다."""
import argparse
from collections import Counter
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import subprocess
from external_fetch import sources
from labels import add_comments,collect,targets
from split import read,write,sha


def main():
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('private',type=Path)
    args.add_argument('probe',type=Path)
    a=args.parse_args();p=a.private.resolve();ext=p/'radarlearn-20261204/data/external'
    rows=read(ext/'charts.tsv')
    physical=[]
    for m in sorted(r['md5'] for r in rows):
        path=next(k for k in (ext/'charts'/(m+'.bms'),ext/'nominated'/(m+'.bms')) if k.is_file())
        physical.append(dict(md5=m,bms=str(path)))
    frozen=ext/'physical.tsv'
    # 처음 복원한 기계의 경로표를 보존하고 새 기계의 절대 경로는 별개로 둔다.
    output_path=frozen
    if frozen.exists() and read(frozen)!=physical:
        original=read(frozen)
        if [r['md5'] for r in original]!=[r['md5'] for r in physical]:
            raise ValueError('동결 원본 목록과 다름')
        output_path=ext/'physical-local.tsv'
    write(output_path,('md5','bms'),physical)
    relative=[dict(md5=r["md5"],bms=str(Path(r["bms"]).relative_to(ext))) for r in physical]
    write(ext/"physical-relative.tsv",("md5","bms"),relative)
    buf=subprocess.check_output([a.probe],input=('\n'.join(r['bms'] for r in physical)+'\n').encode())
    values=list(csv.DictReader(io.StringIO(buf.decode()),delimiter='\t'))
    if [r['md5'] for r in values]!=[r['md5'] for r in physical] or len(values[0])!=245:
        raise ValueError('외부 원본 S 계산 불완전')
    if any(not math.isfinite(float(v)) for r in values for k,v in r.items() if k!='md5'):
        raise ValueError('유한하지 않은 S 출력')
    filename=ext/'native.tsv'
    tmp=filename.with_suffix('.partial')
    tmp.write_bytes(buf)
    if filename.exists() and sha(tmp)!=sha(filename):raise ValueError('동결 외부 S 출력과 다름')
    tmp.replace(filename)
    tags,_=collect(p)
    for key,path in sources(p).items():
        raw=json.loads(path.read_bytes().decode('utf-8-sig'))
        if key=='gachi':
            for row in raw:tags[(row.get('md5','').lower(),'JACK_OR_CHORD','gachi')]='context'
        if key in ('khibine','normal2','gachi'):
            add_comments(tags,key,raw)
            if key=='normal2':
                add_comments(tags,key+'_attributes',({'md5':r.get('md5',''),'comment':r.get('tag','')} for r in raw))
    hard=targets(p)
    summary={}
    for role in sorted({r['role'] for r in rows}):
        ids={r['md5'] for r in rows if r['role']==role}
        output=[dict(md5=m,axis=axis,source=s,evidence=e) for (m,axis,s),e in sorted(tags.items()) if m in ids]
        dest=ext/role
        write(dest/'labels.tsv',('md5','axis','source','evidence'),output)
        write(dest/'hard.tsv',('md5','hard'),(dict(md5=m,hard=hard[m]) for m in sorted(ids&hard.keys())))
        summary[role]=dict(labeled=len({r['md5'] for r in output}),labels=len(output),hard=len(ids&hard.keys()),
                           labels_sha256=sha(dest/'labels.tsv'),hard_sha256=sha(dest/'hard.tsv'))
    info=dict(roles=summary,native_count=len(values),native_sha256=sha(filename),probe_sha256=sha(a.probe),
              physical_sha256=sha(ext/'physical.tsv'))
    (ext/'external.json').write_text(json.dumps(info,indent=2)+'\n')
    print(json.dumps(info))


if __name__=='__main__':
    os.umask(0o077)
    main()
