"""Keep changed native scoring rules from reading stale 7-key values."""
import hashlib
from pathlib import Path


def cache_table():
    digest=hashlib.sha256()
    root=Path(__file__).resolve().parent
    for path in (root.parent/"independent/effort.hpp",root/"gesture.hpp",
                 root/"curves.hpp",root/"points.hpp",root/"native.patch"):
        digest.update(path.read_bytes().replace(b"\r\n",b"\n"))
    return "radar_v53g_"+digest.hexdigest()[:16]+"_chart"


if __name__=="__main__":
    print(cache_table())
