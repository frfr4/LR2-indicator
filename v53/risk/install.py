"""Install the v53C classifier and its isolated 7-key cache on the pinned v52 source tree."""
import shutil
import subprocess
import sys
from pathlib import Path

here=Path(__file__).resolve().parent
root=Path(sys.argv[1]).resolve()
subprocess.run([sys.executable,str(here.parent/"research/install.py"),str(root)],check=True)
for name in ("patternC.hpp","pattern_weights.hpp"):
    shutil.copyfile(here/name,root/"LR2/chart_radar"/name)
patch=(here/"native.patch").read_text(encoding="utf8").encode("utf8")
subprocess.run(["git","apply","--ignore-space-change","-"],input=patch,cwd=root,check=True)
