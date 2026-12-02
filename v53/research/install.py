"""Apply the research candidate on top of the pinned v52 Windows/native source."""
import shutil
import subprocess
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
root = Path(sys.argv[1]).resolve()
hdr = root / "LR2/chart_radar"
command = ["git", "apply", "--ignore-space-change"]
patch = str(here / "native.patch")
subprocess.run([*command, "--check", patch], cwd=root, check=True)
for src in (here.parent / "hand53.hpp", here / "pattern53.hpp", here / "native53.hpp"):
    shutil.copyfile(src, hdr / src.name)
subprocess.run([*command, patch], cwd=root, check=True)
