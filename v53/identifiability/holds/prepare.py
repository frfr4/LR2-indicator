"""원본 바이트를 검증한 후 S 디코더로 두 물리 조건을 함께 측정한다."""
import argparse
from collections import Counter
import csv
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent


def digest(path, algorithm="sha256"):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("prepared", "charts", "openlr", "output"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--scope", choices=("development", "evaluation"), default="development")
    args = parser.parse_args()
    prepared, charts, openlr, output = [x.resolve() for x in (args.prepared,args.charts,args.openlr,args.output)]
    if any(x.is_relative_to(HERE.parents[2]) for x in (charts,output)):
        parser.error("원본 및 산출물은 비공개 폴더를 사용합니다.")
    os.umask(0o077)
    output.mkdir(exist_ok=True,parents=True)
    lock = (output/'prepare.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX)
    # 정답 열을 읽지 않는다. 후보 고정 후에는 동일 추출기를 다른 분할에 적용할 수 있다.
    with np.load(prepared/'s_inputs.npz',allow_pickle=False) as rows:
        take=rows['dev'] if args.scope=="development" else ~rows['dev']
        ids=rows['md'][take].tolist()
    if len(ids)!=len(set(ids)):
        raise ValueError("원본 식별자 중복")
    sources = {}
    for key in ids:
        file = charts/(key+'.bms')
        if file.exists():
            if digest(file,"md5")!=key:
                raise ValueError(f"차분 MD5 불일치 {key}")
            sources[key]=digest(file)
    headers=openlr/'LR2/chart_radar'
    deps=[HERE/'extract.cpp',HERE/'features.hpp',HERE.parent/'events/events.hpp',Path(__file__)]
    header_hash=hashlib.sha256()
    for h in sorted(headers.glob('*.hpp')):
        header_hash.update(h.name.encode()+bytes.fromhex(digest(h)))
    fingerprints = dict(version=1,scope=args.scope,catalog_headers=header_hash.hexdigest(),
                        cpp=subprocess.check_output(['c++','--version'],text=True).splitlines()[0],
                        code={p.name:digest(p) for p in deps},data=digest(prepared/'s_inputs.npz'),
                        source=sources)
    identifier=hashlib.sha256(json.dumps(fingerprints,sort_keys=True).encode()).hexdigest()
    stage=output/identifier
    if stage.exists():
        manifest=json.loads((stage/'manifest.json').read_text())
        for name,checksum in manifest['outputs'].items():
            if digest(stage/name)!=checksum:
                raise ValueError(f"저장 결과 해시 불일치 {name}")
        print(stage)
        return
    with tempfile.TemporaryDirectory(dir=output,prefix='hold-') as temp:
        work=Path(temp)/'data'
        work.mkdir()
        (work/'ids.txt').write_text('\n'.join(ids)+'\n')
        subprocess.run(['c++','-O2','-std=c++17','-I'+str(headers),'-I'+str(openlr/'dep/sqlite'),
                        str(HERE/'extract.cpp'),'-l:libsqlite3.so.0','-o',str(work/'extract')],check=True)
        # 원본 복구와 겹칠 때 미리 검증한 ID만 정밀 추출한다.
        safe=Path(temp)/'charts'
        safe.mkdir()
        for md in sources:
            (safe/(md+'.bms')).symlink_to(charts/(md+'.bms'))
        subprocess.run([str(work/'extract'),str(safe),str(work/'ids.txt'),str(work)],check=True)
        with (work/'status.tsv').open() as fp:
            status=list(csv.DictReader(fp,delimiter='\t'))
        if [r['md5'] for r in status]!=ids:
            raise ValueError("상태표와 대상 목록 불일치")
        counts=Counter(r['code'] for r in status)
        ok=sum(r['code']=='ok' and int(r['hold_starts'])>0 for r in status)
        manifest=dict(fingerprints=fingerprints,counts=dict(counts),with_holds=ok,
                      outputs={name:digest(work/name) for name in ('full.tsv','heads.tsv','status.tsv','ids.txt')})
        (work/'manifest.json').write_text(json.dumps(manifest,indent=2,sort_keys=True)+'\n')
        work.rename(stage)
    print(stage)


if __name__=="__main__":
    main()
