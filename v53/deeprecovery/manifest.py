"""입력 및 계산 소스 체크섬·수치 환경을 기록한다. 개인 기록 내용은 출력하지 않는다."""
from pathlib import Path
import hashlib
import platform
import subprocess
import sys
import numpy as np
import scipy
from movement_inputs import HERE,V53,common


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1<<20),b''): h.update(block)
    return h.hexdigest()


def main():
    root=Path(sys.argv[1]).resolve()
    originals={n:sha(Path(n)) for n in ('universe.tsv','observations.zip','entries.json','mapping.json','clocks')}
    sources={p.name:sha(p) for p in HERE.iterdir() if p.suffix in ('.hpp','.cpp','.sh','.py')}
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=HERE,text=True).strip()
    common.dump(root/'environment.json',{'checkout_at_manifest':commit,'inputs':originals,'sources':sources,
            'exposure_sha256':sha(root/'exposure.tsv'),'gxx':subprocess.check_output(
                ['c++','-dumpfullversion'],text=True).strip(),'python':platform.python_version(),
            'numpy':np.__version__,'scipy':scipy.__version__})

if __name__=='__main__':
    main()
