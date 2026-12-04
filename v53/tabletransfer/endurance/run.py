"""MD5·SHA 검산 후 6,420개 고정 원본에서 두 순서의 물리 특징을 이어서 추출한다."""
import argparse
import fcntl
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent


def sha(raw): return hashlib.sha256(raw).hexdigest()


def atomic(path,raw):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as out:
        tmp=Path(out.name)
        try: out.write(raw)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try: tmp.replace(path)
    finally: tmp.unlink(missing_ok=True)


def source_dirs(table,old):
    paths={}; expected={}
    for root,manifest in ((old,'charts-SHA256SUMS'),(old,'external-SHA256SUMS'),(table,'chart-SHA256SUMS')):
        for line in (root/manifest).read_text().splitlines():
            fingerprint,name=line.split(None,1)
            path=root/name.strip();md=path.stem
            if md in expected and expected[md]!=fingerprint: raise ValueError('source hash conflict')
            paths[md]=path;expected[md]=fingerprint
    if len(paths)!=6420: raise ValueError('expected the frozen union of 6,420 SP7 charts')
    for md,path in paths.items():
        raw=path.read_bytes()
        if hashlib.md5(raw).hexdigest()!=md or sha(raw)!=expected[md]: raise ValueError('source hash '+md)
    return paths,expected


def validate(lines,ids):
    keys=lines[0].split('\t')
    if keys[0]!='md5' or len(keys)!=97 or [x.removeprefix('real_') for x in keys[1:49]]!=[x.removeprefix('shuffle_') for x in keys[49:]]:
        raise ValueError('invalid paired schema')
    for line,md in zip(lines[1:],ids,strict=True):
        key,*v=line.split('\t'); values=list(map(float,v))
        if key!=md or len(values)!=96 or not all(math.isfinite(x) and x>=0 for x in values):
            raise ValueError('invalid feature '+md)
        for a in (0,48):
            for dev in (0,8):
                for r in (0,16,32):
                    j=a+r+dev
                    p,q,t,u=values[j:j+8:2]
                    if p<q or p<t or q<u or t<u: raise ValueError('hand/bound ordering '+md)
                    if r and any(values[j+k]>values[j-16+k] for k in (0,2,4,6)):
                        raise ValueError('service rate monotonicity '+md)


def go(exe,table,old):
    paths,hashes=source_dirs(table,old)
    root=table/'endurance';root.mkdir(exist_ok=True,mode=0o700)
    stamp=sha(exe.read_bytes())+'-'+sha(Path(__file__).read_bytes())
    cache=root/'checkpoints'/stamp;cache.mkdir(parents=True,exist_ok=True,mode=0o700)
    ids=sorted(paths);header=None; all_rows=[]; newly=0
    for start in range(0,len(ids),40):
        part=ids[start:start+40]
        chunk=sha(''.join(k+hashes[k] for k in part).encode())
        final=cache/(chunk+'.tsv')
        if final.is_file():
            data=final.read_bytes()
        else:
            proc=subprocess.run([exe],input=''.join(str(paths[k].resolve())+'\n' for k in part).encode(),
                                capture_output=True)
            if proc.returncode or proc.stderr: raise ValueError(proc.stderr.decode(errors='replace'))
            data=proc.stdout
        lines=data.decode().splitlines()
        validate(lines,part)
        if not final.exists():
            atomic(final,data);newly+=1
        if header is not None and lines[0]!=header: raise ValueError('conflicting schema')
        header=lines[0];all_rows.extend(lines[1:])
        if len(all_rows)%400==0: print('검산 차분',len(all_rows),flush=True)
    output=('\n'.join([header,*all_rows])+'\n').encode()
    atomic(root/'features.tsv',output)
    prov=dict(charts=len(ids),cols_per_arm=48,layouts=6,devices=2,rates=[12,24,48],
              checkpoint_count=(len(ids)+39)//40,source_digest=sha(''.join(k+hashes[k] for k in ids).encode()),
              exe_sha256=sha(exe.read_bytes()),driver_sha256=sha(Path(__file__).read_bytes()),features_sha256=sha(output))
    atomic(root/'manifest.json',(json.dumps(prov,sort_keys=True,indent=2)+'\n').encode())
    print('추출 완료',len(ids),'이번 계산 청크',newly,prov['features_sha256'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('exe',type=Path);p.add_argument('table',type=Path);p.add_argument('old',type=Path)
    a=p.parse_args();root=a.table.resolve()/'endurance'
    if root.is_relative_to(HERE.parents[2]): p.error('비공개 출력 경로가 필요합니다')
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (root/'.lock').open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX);go(a.exe.resolve(),a.table.resolve(),a.old.resolve())
