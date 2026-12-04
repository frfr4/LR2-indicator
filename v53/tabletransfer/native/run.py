"""BMS 원본별 고정 S 산출물을 검산·체크포인트화하고 누적 표를 원자적으로 발행한다."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import itertools
import json
import math
from pathlib import Path
import sqlite3
import subprocess
import tempfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def atomic(path, write):
    with tempfile.NamedTemporaryFile(dir=path.parent,mode='w',delete=False) as f:
        temp=Path(f.name)
        try:
            write(f)
            f.flush()
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def inputs(roots):
    selected={}
    for root in roots:
        if not root.is_dir():
            raise FileNotFoundError(root)
        for p in sorted(root.glob('*.bms')):
            # Prefer the first (new) root if the same bytes are held twice.
            selected.setdefault(p.stem,p)
    return selected


def compute(exe, batch):
    verified={}
    rejected={}
    for md,p in batch:
        data=p.read_bytes()
        sha=digest(data)
        if hashlib.md5(data).hexdigest()!=md:
            raise ValueError(f'MD5 differs from pathname: {p}')
        verified[md]=sha
    result=subprocess.run([exe],input=''.join(str(p.resolve())+'\n' for _,p in batch),
                          text=True,capture_output=True,check=True)
    for line in result.stderr.splitlines():
        path,reason=line.split('\t',1)
        md=Path(path).stem
        if md not in verified or md in rejected:
            raise ValueError('unexpected error row '+md)
        rejected[md]=reason
    lines=result.stdout.splitlines()
    header=lines[0] if lines else None
    records=[]
    seen=set()
    for row in lines[1:]:
        md,*values=row.split('\t')
        if md not in verified or md in seen or md in rejected or len(values)+1!=len(header.split('\t')):
            raise ValueError('unexpected probe row '+md)
        if not all(math.isfinite(float(v)) for v in values):
            raise ValueError('nonfinite probe row '+md)
        records.append((md,verified[md],row,None))
        seen.add(md)
    for md,p in batch:
        if digest(p.read_bytes())!=verified[md]:
            raise ValueError('source changed during extraction '+md)
        if md in rejected:
            records.append((md,verified[md],None,rejected[md]))
        elif md not in seen:
            raise ValueError('missing probe row '+md)
    return header, records


def snapshot(db, root, version):
    header=db.execute("select value from meta where key='header'").fetchone()
    def write(f):
        f.write(header[0]+'\n')
        for line, in db.execute('select line from charts where line is not null order by md'):
            f.write(line+'\n')
    if header:
        atomic(root/'native.tsv',write)
    result={key:value for key,value in db.execute('select key,value from meta')}
    result.pop('header',None)
    result.update(checkpoint=version,complete_rows=db.execute('select count(line) from charts').fetchone()[0],
                  failures=dict(db.execute('select md,error from charts where error is not null order by md')))
    atomic(root/'native-state.json',lambda f:json.dump(result,f,sort_keys=True))
    print(result['complete_rows'], 'scored;', len(result['failures']), 'failed',flush=True)


def run(args):
    exe=args.exe.resolve()
    root=args.work
    cache=root/'native-cache'
    cache.mkdir(parents=True,exist_ok=True,mode=0o700)
    version=digest(exe.read_bytes())+'-'+digest(Path(__file__).read_bytes())
    lock=(cache/'native.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX)
    with sqlite3.connect(cache/(version+'.sqlite')) as db:
        db.execute('create table if not exists charts(md text primary key, sha text not null, line text, error text)')
        db.execute('create table if not exists meta(key text primary key,value text not null)')
        db.execute("insert or replace into meta values('probe_sha256',?)",(digest(exe.read_bytes()),))
        db.execute("insert or replace into meta values('driver_sha256',?)",(digest(Path(__file__).read_bytes()),))
        db.commit()
        old={md:sha for md,sha in db.execute('select md,sha from charts')}
        selected=inputs(args.sources)
        missing=set(old)-set(selected)
        if missing:
            raise ValueError('prior source missing: '+str(len(missing)))
        for md,sha in old.items():
            if digest(selected[md].read_bytes())!=sha: raise ValueError('source changed '+md)
        done=set(old)
        if args.retry_errors:
            done.difference_update(r[0] for r in db.execute('select md from charts where error is not null'))
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            while True:
                # New and old streams both make progress while the source collector runs.
                selected=inputs(args.sources)
                queues=[[item for item in selected.items() if item[1].parent==p and item[0] not in done]
                        for p in args.sources]
                available=sorted([item for q in queues for item in q],key=lambda item:item[0])
                if not available: break
                max_rows=args.chunk*args.jobs
                balanced=[]
                for items in itertools.zip_longest(*queues):
                    balanced.extend(x for x in items if x is not None)
                    if len(balanced)>=max_rows: break
                batch=balanced[:max_rows]
                parts=[batch[j:j+args.chunk] for j in range(0,len(batch),args.chunk)]
                for header,records in pool.map(lambda v:compute(exe,v),parts):
                    if header:
                        names=header.split('\t')
                        if names[:3]!=['md5','s_easy','s_hard'] or len(names)!=len(set(names)):
                            raise ValueError('bad header')
                        previous=db.execute("select value from meta where key='header'").fetchone()
                        if previous and previous[0]!=header: raise ValueError('schema changed')
                        db.execute("insert or ignore into meta values('header',?)",(header,))
                    db.executemany('insert or replace into charts values(?,?,?,?)',records)
                    db.commit()
                    done.update(r[0] for r in records)
                snapshot(db,root,version)
        snapshot(db,root,version)
        return db.execute('select count(*) from charts where error is not null').fetchone()[0]


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('exe',type=Path)
    p.add_argument('work',type=Path)
    p.add_argument('sources',type=Path,nargs='+')
    p.add_argument('--jobs',type=int,default=2)
    p.add_argument('--chunk',type=int,default=16)
    p.add_argument('--retry-errors',action='store_true')
    args=p.parse_args()
    args.sources=[p.resolve() for p in args.sources]
    if args.jobs<1 or args.chunk<1: p.error('jobs and chunk must be positive')
    raise SystemExit(bool(run(args)))
