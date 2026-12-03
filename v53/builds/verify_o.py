"""Verify a downloaded v53O Windows artifact without starting the game."""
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
TABLE = BASE + "charts-v53o.tsv"
OLD = BASE + "charts-v53n.tsv"
CACHE = b"radar_v53o_d254aa5f6b35bcb3_chart"
TABLE_HASH = "9396fa396fe3de6f1800f227db0e7d105477853eaed5bbd33ceb39f806790d9e"


def require(condition, what):
    if not condition:
        raise ValueError(what)


def check(path):
    with zipfile.ZipFile(path) as z, zipfile.ZipFile(
        HERE / "OpenLR2_v53N_Windows_x64_candidate.zip"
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
        require(b"charts-v53o.tsv" in exe and CACHE in exe, "O runtime")
        table = z.read(TABLE)
        packed = HERE.parent / "returns/results/charts-v53o.tsv.gz"
        require(table == gzip.decompress(packed.read_bytes()), "table differs from research")
        require(sha256(table).hexdigest() == TABLE_HASH, TABLE)
        rows = [r.split(b"\t") for r in table.splitlines()]
        require(all(len(row) == 15 for row in rows), "table format")
        require(len(rows) == len({r[0] for r in rows}) == 6238, "chart identity")
        require(Counter(r[-1] for r in rows) == {b"timed":2835, b"summary":3403}, "provenance")
        handoff = (HERE.parent / "returns" / HANDOFF).read_bytes()
        require(z.read(HANDOFF).replace(b"\r\n", b"\n") == handoff.replace(b"\r\n", b"\n"), HANDOFF)
        changed = [n for n in names if n not in (GAME, TOOL, TABLE, HANDOFF)
                   and z.read(n) != prior.read(n)]
        require(not changed, "unexpected changes to previous game assets")
        print("Other files differing from N:", changed)
        print("ZIP", len(names), "entries", path.stat().st_size, "bytes", sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    check(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "OpenLR2_v53O_Windows_x64_candidate.zip")
