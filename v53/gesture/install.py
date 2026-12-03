"""Install G into a copy of the v53F native tree."""
from cache_id import cache_table
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def install(root):
    headers = root / "LR2/chart_radar"
    if not (headers / "score.hpp").is_file():
        raise ValueError("Apply v53/independent/install.py to a restored E tree first")
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(root.parent)}
    patch = str(HERE / "native.patch")
    subprocess.run(["git", "apply", "--check", patch], cwd=root, env=env, check=True)
    for name in ("gesture.hpp", "curves.hpp", "points.hpp"):
        shutil.copyfile(HERE / name, headers / name)
    subprocess.run(["git", "apply", patch], cwd=root, env=env, check=True)
    catalog = headers / "catalog.hpp"
    source = catalog.read_text()
    if source.count("radar_v53g_chart") != 3:
        raise RuntimeError("Unexpected cache lookup or write paths")
    catalog.write_text(source.replace("radar_v53g_chart", cache_table()))
    if "v53::gesture::score(" not in (headers / "model44.hpp").read_text():
        raise RuntimeError("G was not installed")


if __name__ == "__main__":
    install(Path(sys.argv[1]).resolve())
