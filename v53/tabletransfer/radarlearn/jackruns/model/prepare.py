"""기존 독립 C++의 JACK 입력을 항등 계수로 재생하여 새 768개 원본의 반올림 전 S를 복원한다."""
import argparse
import csv
import io
import os
from pathlib import Path
import subprocess


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("private",type=Path)
    ap.add_argument("return_external",type=Path,help="returns/external.cpp에서 빌드한 C++")
    a=ap.parse_args()
    os.umask(0o077)
    p=a.private.resolve()
    data=p/"radarlearn-20261204/data/external"
    out=p/"jackruns-20261204/model"
    out.mkdir(mode=0o700,parents=True,exist_ok=True)
    weights=out/"identity.txt"
    weights.write_text("1 0 0 0 0 0 0 0 0 0 0\n")
    with (data/"physical.tsv").open() as f: rows=list(csv.DictReader(f,delimiter="\t"))
    if len(rows)!=768:raise ValueError("외부 원본 수 확인 필요")
    from_paths=[str(data/"charts"/(r["md5"]+".bms")) if (data/"charts"/(r["md5"]+".bms")).is_file()
                else str(data/"nominated"/(r["md5"]+".bms")) for r in rows]
    raw=subprocess.run([a.return_external.resolve(),weights],input="\n".join(from_paths)+"\n",
                       text=True,capture_output=True,check=True).stdout
    if [r['md5'] for r in csv.DictReader(io.StringIO(raw),delimiter="\t")]!=[r["md5"] for r in rows]:
        raise ValueError("외부 원본 MD5 불일치")
    target=out/"external-raw.tsv"
    if target.is_file() and target.read_text()!=raw:raise ValueError("기존 원시 기준과 재생 불일치")
    partial=target.with_suffix(".partial")
    partial.write_text(raw)
    partial.replace(target)


if __name__=="__main__":
    main()
