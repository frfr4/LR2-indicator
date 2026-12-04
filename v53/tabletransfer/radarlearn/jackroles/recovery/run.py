"""2개 추출 작업과 단일 수치 최적화로 실행하며, 동결본이 있으면 보존된 후보만 재검산한다."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import fcntl

HERE=Path(__file__).resolve().parent


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def run(private,source):
    os.umask(0o077)
    env=os.environ.copy()
    env.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    dest=private/'jackroles-recovery-20261204';dest.mkdir(exist_ok=True)
    lock=(dest/'run.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    with tempfile.TemporaryDirectory(dir=dest) as td:
        tmp=Path(td)
        for unit in ('measure','score'):
            build=['c++','-std=c++17','-O3']
            if unit=='measure':build.extend(['-I'+str(source/'LR2/chart_radar'),'-I'+str(source/'dep/sqlite')])
            build.append(str(HERE/(unit+'.cpp')))
            if unit=='measure':build.append('-l:libsqlite3.so.0')
            build.extend(['-o',str(tmp/unit)]);subprocess.run(build,check=True,env=env)
            if (dest/unit).exists():
                if sha(dest/unit)!=sha(tmp/unit):raise ValueError('기존 실행 파일과 다른 빌드: '+unit)
            else:(tmp/unit).replace(dest/unit)
    frozen=dest/'frozen.json'
    def execute(file,*args):
        subprocess.run([sys.executable,'-B',str(HERE/file),*(str(a) for a in args)],env=env,check=True)
    if frozen.exists():
        r=json.loads(frozen.read_bytes());inputs=json.loads((dest/'inputs.json').read_bytes())
        expected={HERE/'train.py':inputs['training'],HERE/'protocol.md':r['spec_sha256'],dest/'features.tsv':r['feature_sha256'],
                  dest/'predictions.tsv':r['predictions'],dest/'measure':inputs['motion']['source']['measure']}
        if any(sha(p)!=h for p,h in expected.items()):raise ValueError('동결된 입력·소스·예측 지문 불일치')
    else:
        execute('extract.py',private,dest/'measure')
        execute('train.py',private)
    execute('evaluate.py',private)
    execute('publish.py',private,dest/'public')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('private',type=Path);ap.add_argument('source',type=Path)
    a=ap.parse_args();run(a.private.resolve(),a.source.resolve())
