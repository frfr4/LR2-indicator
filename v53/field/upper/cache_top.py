"""Include the L.1 model and the upper extension in the cache ID."""
from pathlib import Path
import hashlib

HERE=Path(__file__).resolve().parent


def cache_table():
    import sys
    sys.path.insert(0,str(HERE.parent/"ruler"))
    from cache_unit import cache_table as prior
    digest=hashlib.sha256(prior().encode())
    for name in ("upper.hpp","install.py"):
        digest.update((HERE/name).read_bytes().replace(b"\r\n",b"\n"))
    return "radar_v53l2_"+digest.hexdigest()[:16]+"_chart"


if __name__=="__main__":
    print(cache_table())
