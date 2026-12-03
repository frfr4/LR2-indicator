"""Version only the new scoring inputs and native installation."""
import hashlib
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "field/upper"))
from cache_top import cache_table as parent_cache


def cache_table():
    digest = hashlib.sha256(parent_cache().encode())
    for name in ("range_m.hpp", "anchors_m.hpp", "install.py"):
        digest.update((HERE/name).read_bytes().replace(b"\r\n", b"\n"))
    return "radar_v53m_" + digest.hexdigest()[:16] + "_chart"


if __name__ == "__main__":
    print(cache_table())
