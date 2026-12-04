"""공개 StepManiaOnline 미러에서 고정한 SM 채보만 받아 SHA-256을 확인한다."""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
import zlib

HERE = Path(__file__).resolve().parent


def sha256(blob):
    return hashlib.sha256(blob).hexdigest()


def get_range(url, first, last, size):
    if not 0 <= first <= last < size:
        raise ValueError("ZIP 범위를 벗어난 읽기")
    request = urllib.request.Request(url, headers={
        "User-Agent": "OpenLR2-simfile-audit/1.0", "Range": f"bytes={first}-{last}",
        "Accept-Encoding": "identity"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=25) as response:
                if response.status != 206 or response.getheader("Content-Range") != f"bytes {first}-{last}/{size}":
                    raise ValueError("미러가 이 ZIP의 요청 범위를 제공하지 않았습니다")
                blob = response.read(last-first+2)
            if len(blob) != last-first+1:
                raise OSError("불완전한 구간 응답")
            return blob
        except (urllib.error.URLError, TimeoutError, OSError):
            if attempt == 2:
                raise
            time.sleep(attempt+1)


def directory(pack):
    size, start, length = pack["zip_bytes"], pack["directory_offset"], pack["directory_bytes"]
    blob = get_range(pack["download"], start, size-1, size)
    if sha256(blob[:length]) != pack["directory_sha256"]:
        raise ValueError("공개 ZIP의 중앙 디렉터리 SHA-256 변경")
    # 미디어를 전송하지 않고 중앙 디렉터리만 원래 오프셋의 희소 파일에 배치한다.
    with tempfile.TemporaryFile() as sparse:
        sparse.seek(start)
        sparse.write(blob)
        with zipfile.ZipFile(sparse) as archive:
            members = archive.infolist()
    result = {info.filename:info for info in members}
    if len(members) != pack["archive_entries"] or any(
            sum(i.filename == member["member"] for i in members) != 1 for member in pack["members"]):
        raise ValueError("ZIP 중앙 디렉터리의 개수 또는 멤버 이름 불일치")
    return result


def fetch_member(pack, info, member, folder):
    out = folder / member["local_name"]
    if out.is_file():
        if sha256(out.read_bytes()) != member["sha256"]:
            raise ValueError(f"기존 파일 SHA-256 불일치: {out}")
        return
    if info.file_size != member["bytes"] or info.CRC != int(member["crc32"],16) or info.flag_bits & 1:
        raise ValueError(f"압축 멤버 명세 불일치: {info.filename}")
    url, size, start = pack["download"], pack["zip_bytes"], info.header_offset
    header = get_range(url, start, start+29, size)
    if header[:4] != b"PK\x03\x04":
        raise ValueError("ZIP 멤버 헤더 오류")
    n,e = struct.unpack_from("<HH",header,26)
    start += 30+n+e
    blob = get_range(url, start, start+info.compress_size-1, size)
    if info.compress_type == zipfile.ZIP_DEFLATED:
        blob = zlib.decompress(blob,-15)
    elif info.compress_type != zipfile.ZIP_STORED:
        raise ValueError("지원하지 않는 ZIP 압축")
    if len(blob)!=member["bytes"] or zlib.crc32(blob)!=info.CRC or sha256(blob)!=member["sha256"]:
        raise ValueError(f"실측 멤버 해시 오류: {info.filename}")
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_bytes(blob)
        try:
            os.link(tmp,out)
        except FileExistsError:
            if sha256(out.read_bytes()) != member["sha256"]:
                raise
    finally:
        tmp.unlink(missing_ok=True)


def restore(pack, out, workers):
    folder = out / str(pack["smo_id"])
    folder.mkdir(parents=True,exist_ok=True)
    selected = pack["members"]
    def missing(member):
        p = folder / member["local_name"]
        if not p.exists():
            return True
        if sha256(p.read_bytes()) != member["sha256"]:
            raise ValueError(f"기존 파일 SHA-256 불일치: {p}")
        return False
    pending = [member for member in selected if missing(member)]
    if pending:
        names = directory(pack)
        with concurrent.futures.ThreadPoolExecutor(workers) as pool:
            jobs = [pool.submit(fetch_member,pack,names[m["member"]],m,folder) for m in pending]
            for job in jobs:
                job.result()
    print(f"{pack['smo_id']} {pack['name']}  SM {len(selected)}개 확인, 이번 다운로드 {len(pending)}개",flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory",type=Path,help="저장소 밖의 비공개 수집 디렉터리")
    cli.add_argument("--pack",type=int,action="append",help="수집할 SMO 팩 ID (기본은 전부)")
    cli.add_argument("--workers",type=int,default=5)
    cli.add_argument("--manifest",type=Path,default=HERE/"sources.json")
    args = cli.parse_args()
    root = HERE.parents[2]
    if args.directory.resolve().is_relative_to(root):
        cli.error("공개 프로젝트 밖의 수집 디렉터리가 필요합니다")
    if args.workers < 1:
        cli.error("workers는 양수여야 합니다")
    os.umask(0o077)
    packs = json.loads(args.manifest.read_bytes())["packs"]
    ids = {p["smo_id"] for p in packs}
    if args.pack and not set(args.pack) <= ids:
        cli.error("출처 명세에 없는 팩")
    for p in packs:
        for m in p["members"]:
            if not re.fullmatch(r"[0-9]+\.sm",m["local_name"]):
                raise ValueError("명세에 잘못된 SM 파일명")
        if args.pack is None or p["smo_id"] in args.pack:
            restore(p,args.directory,args.workers)


if __name__ == "__main__":
    main()
