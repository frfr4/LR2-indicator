"""Verify a downloaded v53M Windows artifact without starting the game."""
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
TABLE = BASE + "charts-v53m.tsv"
OLD = BASE + "charts-v53l2.tsv"
CACHE = b"radar_v53m_c63c0fd33f043f72_chart"
TABLE_HASH = "e1d93fea88afaa29d5871bac7134f7114e18bd0f59bda3ccc4142933ca6ba359"


def require(condition, what):
    if not condition:
        raise ValueError(what)


def check(path):
    with zipfile.ZipFile(path) as z, zipfile.ZipFile(
        HERE / "OpenLR2_v53L2_Windows_x64_candidate.zip"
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
        require(b"charts-v53m.tsv" in exe and CACHE in exe, "M runtime")
        table = z.read(TABLE)
        packed = HERE.parent / "range/results/charts-v53m.tsv.gz"
        require(table == gzip.decompress(packed.read_bytes()), "table differs from research")
        require(sha256(table).hexdigest() == TABLE_HASH, TABLE)
        rows = [r.split(b"\t") for r in table.splitlines()]
        require(all(len(row) == 15 for row in rows), "table format")
        require(len(rows) == len({r[0] for r in rows}) == 6238, "chart identity")
        require(Counter(r[-1] for r in rows) == {b"timed":2755, b"summary":3483}, "provenance")
        handoff = (HERE.parent / "range" / HANDOFF).read_bytes()
        require(z.read(HANDOFF).replace(b"\r\n", b"\n") == handoff.replace(b"\r\n", b"\n"), HANDOFF)
        changed = [n for n in names if n not in (GAME, TOOL, TABLE, HANDOFF)
                   and z.read(n) != prior.read(n)]
        require(not changed, "unexpected changes to previous game assets")
        print("Other files differing from L.2:", changed)
        print("ZIP", len(names), "entries", path.stat().st_size, "bytes", sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    check(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "OpenLR2_v53M_Windows_x64_candidate.zip")
