"""Include the frozen J formula and all K extensions in the native cache ID."""
from pathlib import Path
import hashlib

HERE=Path(__file__).resolve().parent


def cache_table():
    import sys
    sys.path.insert(0,str(HERE.parent/"transfer"))
    from cache_j import cache_table as prior
    digest=hashlib.sha256(prior().encode())
    for name in ("articulation.hpp","model_k.hpp","points_k.hpp","install.py"):
        digest.update((HERE/name).read_bytes().replace(b"\r\n",b"\n"))
    return "radar_v53k_"+digest.hexdigest()[:16]+"_chart"


if __name__=="__main__":
    print(cache_table())
