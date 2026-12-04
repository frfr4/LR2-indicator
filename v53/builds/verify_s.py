"""다운로드한 v53S Windows ZIP을 풀거나 게임을 실행하지 않고 검산한다."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
from pathlib import Path
import struct
import zipfile

from verify_p import BASE, GAME, HANDOFF, HERE, TOOL, require

PREVIOUS = HERE / "OpenLR2_v53P_Windows_x64_candidate.zip"
PREVIOUS_SHA = "ba56e187875cf65cea3eb8652b0757d14b3222d448177e3bf10f9013b960b1f4"
TABLE = BASE + "charts-v53s.tsv"
TABLE_SHA = "0113e016ca6c3264774e7d9bdb8d0f6fa67d4f7f833ebdeaad1e7ac13a49e18b"
HANDOFF_SHA = "4af6b6e7f14c4abbb4239c49e0fd3b8a7162de216319c37a17fba932c1a95e95"
MODEL = HERE.parent / "fingering"


def check_pe(name, data):
    require(len(data) >= 64 and data.startswith(b"MZ"), f"{name} DOS 헤더")
    offset, = struct.unpack_from("<I", data, 60)
    require(64 <= offset <= len(data) - 26, f"{name} PE 헤더 위치")
    require(data[offset:offset+6] == b"PE\0\0\x64\x86", f"{name} AMD64")
    require(struct.unpack_from("<H", data, offset+24)[0] == 0x20b, f"{name} PE32+")


def check(path, expected_sha=None):
    digest = sha256(path.read_bytes()).hexdigest()
    if expected_sha is not None:
        require(digest == expected_sha.lower().removeprefix("sha256:"), "Actions 아티팩트 SHA-256")
    require(sha256(PREVIOUS.read_bytes()).hexdigest() == PREVIOUS_SHA, "비교용 P 원본 ZIP")
    with zipfile.ZipFile(PREVIOUS) as previous, zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        fixed = set(previous.namelist()) - {GAME, TOOL, HANDOFF, BASE + "charts-v53p.tsv"}
        require(len(fixed) == 150, "P의 고정 파일 수")
        require(archive.testzip() is None, "ZIP CRC")
        require(len(names) == len({name.casefold() for name in names}), "ZIP 경로 중복")
        require(set(names) == fixed | {GAME, TOOL, HANDOFF, TABLE}, "S 패키지 파일 구성")
        for name in sorted(fixed):
            require(archive.read(name) == previous.read(name), f"P 원본과 다름: {name}")

        for name in (GAME, TOOL, "fmod.dll"):
            data = archive.read(name)
            check_pe(name, data)
            print(name, len(data), sha256(data).hexdigest())
        game = archive.read(GAME)
        for marker in (b"radar_v53s_11f9f99114b3356a_chart",
                       b"selection_stats_v53s_11f9f99114b3356a", b"charts-v53s.tsv"):
            require(marker in game, f"S 게임 실행 마커 {marker.decode()}")

        table = archive.read(TABLE)
        require(sha256(table).hexdigest() == TABLE_SHA, "S 카탈로그 SHA-256")
        require(table == gzip.decompress((MODEL / "results/charts-v53s.tsv.gz").read_bytes()),
                "S 연구 카탈로그와 바이트 일치")
        rows = [line.split(b"\t") for line in table.splitlines()]
        require(len(rows) == len({row[0] for row in rows}) == 6238, "6,238개 고유 차분")
        require(all(len(row) == 15 for row in rows), "S 카탈로그 열 수")
        require(Counter(row[-1] for row in rows) == {b"timed": 2640, b"summary": 3598},
                "카탈로그 원천별 행 수")

        # 동결한 소스 43b2208의 인수인계에 배포 서문과 UTF-8 BOM을 붙인 원문이다.
        notes = archive.read(HANDOFF)
        require(sha256(notes).hexdigest() == HANDOFF_SHA, "S 인수인계 원문")
    print("P 공통 파일 150개 바이트 일치 · S 카탈로그 6,238행 · S 인수인계 일치")
    print("ZIP", len(names), "파일", path.stat().st_size, "바이트", digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", nargs="?", type=Path, default=HERE / "OpenLR2_v53S_Windows_x64.zip")
    parser.add_argument("--sha256", help="Actions API가 반환한 ZIP digest")
    args = parser.parse_args()
    check(args.zip, args.sha256)
