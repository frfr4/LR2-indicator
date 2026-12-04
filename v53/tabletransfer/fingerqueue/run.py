"""저장된 소스·체크포인트로 난도와 재타 레이더를 CPU에서 연속 실행한다."""
import argparse
import fcntl
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def run(private, source):
    os.umask(0o077)
    if private.is_relative_to(HERE.parents[2]):
        raise ValueError("비공개 폴더는 저장소 밖에 두세요")
    out=private/"fingerqueue-20261204"
    out.mkdir(exist_ok=True)
    env=dict(os.environ,OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1")
    stages=[
        (HERE/"extract.py",[private,source]),
        (HERE/"train.py",[private]),
        (HERE/"validation/evaluate.py",[private]),
        (HERE.parent/"radarlearn/jackroles/recovery/run.py",[private,source]),
    ]
    with (out/"campaign.lock").open("a") as lock, (out/"campaign.log").open("a") as log:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for script,args in stages:
            print(script.relative_to(HERE.parent),file=log,flush=True)
            subprocess.run([sys.executable,"-B",script,*args],env=env,stdout=log,stderr=log,check=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private",type=Path)
    parser.add_argument("source",type=Path)
    args=parser.parse_args()
    run(args.private.resolve(),args.source.resolve())
