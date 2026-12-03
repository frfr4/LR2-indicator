"""Install F into a copy of the v53E native tree."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def install(root):
    headers = root / "LR2/chart_radar"
    if not (headers / "attribution.hpp").is_file():
        raise ValueError("Apply v53/attribution/install.py to a restored D tree first")
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(root.parent)}
    patch = str(HERE / "native.patch")
    subprocess.run(["git", "apply", "--check", patch], cwd=root, env=env, check=True)
    for name in ("effort.hpp", "response.hpp", "score.hpp"):
        shutil.copyfile(HERE / name, headers / name)
    subprocess.run(["git", "apply", patch], cwd=root, env=env, check=True)
    if "v53::independent::score(" not in (headers / "model44.hpp").read_text():
        raise RuntimeError("F was not installed")


if __name__ == "__main__":
    install(Path(sys.argv[1]).resolve())
