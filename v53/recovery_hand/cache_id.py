"""Invalidate native timing scores whenever the installed formulas change."""
from pathlib import Path
import hashlib


def cache_table():
    root=Path(__file__).resolve().parent
    digest=hashlib.sha256()
    for path in (root.parent/"independent/effort.hpp",root.parent/"gesture/gesture.hpp",
                 root/"fingers.hpp",root/"rating.hpp",root/"model_h.hpp",root/"install.py"):
        digest.update(path.read_bytes().replace(b"\r\n",b"\n"))
    return "radar_v53h_"+digest.hexdigest()[:16]+"_chart"


if __name__=="__main__":
    print(cache_table())
