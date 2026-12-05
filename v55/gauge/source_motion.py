"""Reproduce source-only representative diagnostics; raw BMS remain private."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main(args):
    assert not args.private.resolve().is_relative_to(REPO)
    chosen=json.loads((HERE/'representatives.json').read_text())['selected']
    binary=args.private/'source-motion';source=HERE/'source_motion.cpp'
    flags=['c++','-std=c++17','-O2','-I',str(args.native/'LR2/chart_radar')]
    subprocess.run([*flags,str(source),'-o',str(binary)],check=True)
    deps=subprocess.check_output([*flags,'-MM',str(source)],text=True)
    files=[Path(p).resolve() for p in shlex.split(deps.replace('\\\n',' ').split(':',1)[1])]
    dependencies={('native/'+p.relative_to(args.native).as_posix() if p.is_relative_to(args.native)
        else 'repository/'+p.relative_to(REPO).as_posix()):sha(p) for p in files}
    paths=[]
    for row in chosen:
        path=args.private/'representatives/charts'/(row['md5']+'.bms')
        assert sha(path)==row['original']['sha256']
        assert hashlib.md5(path.read_bytes()).hexdigest()==row['md5']
        paths.append(path)
    raw=subprocess.check_output([str(binary),*map(str,paths)])
    (args.private/'representatives/source-motion.jsonl').write_bytes(raw)
    rows=[json.loads(line) for line in raw.splitlines()]
    result=dict(schema='v55-gauge-source-motion-diagnosis-1',original_charts=len(rows),
        actual_parser='S/v54 read_sp7.hpp, native MD5 seed, original BPM/STOP/LN and onsets',
        charts=rows,new_fits=0,independent_accuracy_evaluation=False,
        note='Raw original timing and note placements remain private; these are aggregate decoded measurements. A hold count is not a calibrated human difficulty target.',
        source_sha256=sha(Path(__file__)),binary_sha256=sha(binary),dependencies_sha256=dependencies)
    (HERE/'source-motion.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(rows,ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('native',type=Path);p.add_argument('private',type=Path)
    main(p.parse_args())
