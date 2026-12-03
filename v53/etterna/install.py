"""Install the experimental eight-axis calculation on a restored v53C source tree."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent


def install(root):
    hdr=root/"LR2/chart_radar"
    if not (hdr/"patternC.hpp").is_file():
        raise ValueError("install v53/risk on the pinned v52 source first")
    env={**os.environ,"GIT_CEILING_DIRECTORIES":str(root.parent)}
    subprocess.run(["git","apply","--check",str(HERE/"native.patch")],cwd=root,env=env,check=True)
    for name in ("etterna_attribution.hpp","etterna_weights.hpp"):
        shutil.copyfile(HERE/name,hdr/name)
    subprocess.run(["git","apply",str(HERE/"native.patch")],cwd=root,env=env,check=True)
    if "v53::etterna::classify(" not in (hdr/"model44.hpp").read_text():
        raise RuntimeError("native patch was skipped")


if __name__=="__main__":
    install(Path(sys.argv[1]).resolve())
