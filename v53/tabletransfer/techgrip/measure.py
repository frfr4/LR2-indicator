"""기존 시계·BMS 원본에서 정답 없이 손동작을 추출한다. 개별 산출물은 비공개 경로에 둔다."""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
CLOCK_SHA = "848c728013b5b0f68ad28441b5f2fd6fec9ed45def059985c06bcec74b8670a7"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def parse(data):
    out = {}
    for line in data.decode().splitlines():
        md, work = line.split("\t")
        value = float(work)
        if md in out or not math.isfinite(value) or value < 0:
            raise ValueError("중복 또는 잘못된 비용")
        out[md] = value
    return out


def direct(exe, directories, keys):
    paths = []
    for md in sorted(keys):
        path = next((d/(md+".bms") for d in directories if (d/(md+".bms")).is_file()), None)
        if path is None:
            raise FileNotFoundError(md)
        if hashlib.md5(path.read_bytes()).hexdigest() != md:
            raise ValueError("차분 MD5 불일치")
        paths.append(str(path))
    result = parse(subprocess.check_output([exe, "--bms"], input=("\n".join(paths)+"\n").encode()))
    if set(result) != set(keys):
        raise ValueError("원본 재생 누락")
    return result


def publish(path, blob):
    temp = path.with_suffix(".partial")
    temp.write_bytes(blob)
    temp.replace(path)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("exe","clocks","charts","out"):
        p.add_argument(name,type=Path)
    p.add_argument("--extra-charts",type=Path,action="append",default=[])
    args = p.parse_args()
    directories = [args.charts,*args.extra_charts]
    if args.out.resolve().is_relative_to(HERE.parents[2]):
        p.error("개별 동작 비용은 저장소 밖에 기록하세요")
    args.out.mkdir(mode=0o700,exist_ok=True,parents=True)
    os.umask(0o077)
    if digest(args.clocks) != CLOCK_SHA:
        raise ValueError("기존 시계 버전 불일치")
    blind_file = HERE.parent/"blind30/blind.csv"
    with blind_file.open(encoding="utf-8-sig") as src:
        blind = {parse_qs(urlparse(r["채보 보기"]).query)["md5"][0] for r in csv.DictReader(src)}
    with args.clocks.open("rb") as src:
        archived = parse(subprocess.check_output([args.exe,"--clocks"],stdin=src))
    first = direct(args.exe,directories,blind)
    old = set(archived)
    all_keys = old | blind
    if (len(old),len(blind),len(all_keys)) != (2835,30,2838):
        raise ValueError("기존 시계와 30개 추출표 대조 실패")
    features = archived | first
    diffs = [abs(features[k]-archived[k]) for k in old & blind]
    if max(diffs)>1.e-9:
        raise ValueError("30개 원본과 기존 시계 비용 불일치")
    path = args.out/"features.tsv"
    publish(path,("md5\twork\n"+"".join(f"{k}\t{features[k]:.17g}\n" for k in sorted(features))).encode())
    print(f"{len(features)}개 동작 비용 완료. 나머지 {len(old-blind)}개 원본 대조 중", flush=True)
    second = direct(args.exe,directories,old-blind)
    all_direct = first | second
    errors = [abs(all_direct[k]-archived[k]) for k in old]
    if max(errors)>1.e-9:
        raise ValueError("전체 원본과 기존 시계 비용 불일치")
    sources = [Path(__file__),HERE/"measure.hpp",HERE/"measure.cpp",args.exe,path,blind_file]
    output = dict(rows=len(features),archived=len(old),direct=len(all_direct),blind=len(blind),
                  overlap=len(blind&old),max_clock_bms_abs=max(errors),exact_clock_bms=sum(e==0. for e in errors),
                  blind_max_clock_bms_abs=max(diffs),clocks_sha256=CLOCK_SHA,
                  sha256={p.name:digest(p) for p in sources})
    publish(args.out/"measure.json",(json.dumps(output,indent=2)+"\n").encode())
    print(json.dumps(output),flush=True)


if __name__ == "__main__":
    main()
