"""Verify a downloaded v53P Windows artifact without starting the game."""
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
TABLE = BASE + "charts-v53p.tsv"
OLD = BASE + "charts-v53o.tsv"
CACHE = b"radar_v53p_0b0584475fa45f0b_chart"
TABLE_HASH = "8a2badb4acfa3fc5625249de859d306959ad605de581d47257e7390196e2196f"


def require(condition, what):
    if not condition:
        raise ValueError(what)


def check(path):
    with zipfile.ZipFile(path) as z, zipfile.ZipFile(
        HERE / "OpenLR2_v53O_Windows_x64_candidate.zip"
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
        require(b"charts-v53p.tsv" in exe and CACHE in exe, "P runtime")
        table = z.read(TABLE)
        packed = HERE.parent / "cadence/results/charts-v53p.tsv.gz"
        require(table == gzip.decompress(packed.read_bytes()), "table differs from research")
        require(sha256(table).hexdigest() == TABLE_HASH, TABLE)
        rows = [r.split(b"\t") for r in table.splitlines()]
        require(all(len(row) == 15 for row in rows), "table format")
        require(len(rows) == len({r[0] for r in rows}) == 6238, "chart identity")
        require(Counter(r[-1] for r in rows) == {b"timed":2640, b"summary":3598}, "provenance")
        handoff = (HERE.parent / "cadence" / HANDOFF).read_bytes()
        require(z.read(HANDOFF).replace(b"\r\n", b"\n") == handoff.replace(b"\r\n", b"\n"), HANDOFF)
        changed = [n for n in names if n not in (GAME, TOOL, TABLE, HANDOFF)
                   and z.read(n) != prior.read(n)]
        require(not changed, "unexpected changes to previous game assets")
        print("Other files differing from O:", changed)
        print("ZIP", len(names), "entries", path.stat().st_size, "bytes", sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    check(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "OpenLR2_v53P_Windows_x64_candidate.zip")
