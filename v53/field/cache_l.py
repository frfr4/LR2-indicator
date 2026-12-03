"""Include the K.1 formula and the L phrase detector in the cache ID."""
from pathlib import Path
import hashlib

HERE=Path(__file__).resolve().parent


def cache_table():
    import sys
    sys.path.insert(0,str(HERE.parent/"articulation"))
    from cache_k import cache_table as prior
    digest=hashlib.sha256(prior().encode())
    for name in ("field.hpp","install.py"):
        digest.update((HERE/name).read_bytes().replace(b"\r\n",b"\n"))
    return "radar_v53l_"+digest.hexdigest()[:16]+"_chart"


if __name__=="__main__":
    print(cache_table())
