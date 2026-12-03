"""Verify a downloaded v53L.2 Windows artifact without starting the game."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import gzip
import struct
import sys
import zipfile

HERE = Path(__file__).resolve().parent
GAME = "OpenLR2_indicator Patched.exe"
TOOL = "OpenLR2HandRisk.exe"
HANDOFF = "인수인계.TXT"
BASE = "LR2files/Theme/KCOOL_WMIX_FHD/WMIX/select/radar/"
TABLE = BASE + "charts-v53l2.tsv"
OLD = BASE + "charts-v53.tsv"
CACHE = b"radar_v53l2_9c5fdffd6b7b8c55_chart"
TABLE_HASH = "3c55ae506216cfbf736ebe23426f522441db0507569c9f8ebecce291bbc130a5"


def require(condition, what):
    if not condition:
        raise ValueError(what)


def check(path):
    with zipfile.ZipFile(path) as z, zipfile.ZipFile(
        HERE / "OpenLR2_v53C_Windows_x64_candidate.zip"
    ) as prior:
        names = z.namelist()
        require(z.testzip() is None, "CRC")
        require(len(names) == len(set(n.casefold() for n in names)), "duplicate path")
        require(set(names) == (set(prior.namelist()) - {OLD}) | {TABLE}, "package layout")
        for name in (GAME, TOOL, "fmod.dll"):
            data = z.read(name)
            off, = struct.unpack_from("<I", data, 60)
            require(data[:2] == b"MZ" and data[off:off+6] == b"PE\0\0\x64\x86", name)
            require(struct.unpack_from("<H", data, off+24)[0] == 0x20b, name+" PE32+")
            print(name, len(data), sha256(data).hexdigest())
        exe = z.read(GAME)
        require(b"charts-v53l2.tsv" in exe and CACHE in exe, "L.2 runtime")
        table = z.read(TABLE)
        packed = HERE.parent / "field/upper/results/charts-v53l2.tsv.gz"
        require(table == gzip.decompress(packed.read_bytes()), "table differs from research")
        require(sha256(table).hexdigest() == TABLE_HASH, TABLE)
        rows = [r.split(b"\t") for r in table.splitlines()]
        require(all(len(row) == 15 for row in rows), "table format")
        require(len({r[0] for r in rows}) == 6238, "chart identity")
        require(Counter(r[-1] for r in rows) == {b"timed":2627, b"summary":3611}, "provenance")
        handoff = (HERE.parent / "windows" / HANDOFF).read_bytes()
        require(z.read(HANDOFF).replace(b"\r\n", b"\n") == handoff.replace(b"\r\n", b"\n"), HANDOFF)
        changed = [n for n in names if n not in (GAME, TOOL, TABLE, HANDOFF)
                   and z.read(n) != prior.read(n)]
        print("Other files differing from C:", changed)
        print("ZIP", len(names), "entries", path.stat().st_size, "bytes", sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    check(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "OpenLR2_v53L2_Windows_x64_candidate.zip")
