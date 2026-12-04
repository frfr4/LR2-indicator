"""공개 표에서 결정한 100차분의 두 검산 실행 파일을 직접 실행해 원시 64비트 값을 대조한다."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess

from speed import CHECK_DOMAIN


def keys_for_check(path):
    charts = set()
    for name in ("satellite", "stella", "insane", "overjoy"):
        with (path / (name+".json")).open(encoding="utf-8-sig") as stream:
            charts.update(str(r["md5"]).lower() for r in json.load(stream))
    selected = sorted(charts,key=lambda k:hashlib.sha256(CHECK_DOMAIN+k.encode()).digest())
    checked = selected[:16]
    queue = selected[16:] + checked
    for i,k in enumerate(checked):
        queue.remove(k)
        queue.insert(i*max(1,len(queue)//16),k)
    domain = b"speed-specialization-2026/"
    return sorted(queue[:292],key=lambda k:hashlib.sha256(domain+k.encode()).digest())[:100]


def rows_from(source, data):
    if source.suffix==".tsv":
        output=source.read_text()
    else:
        p=subprocess.run([source.resolve()],input=data,capture_output=True,text=True,check=True)
        output=p.stdout
    return [line.split("\t") for line in output.splitlines()]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ("table_root","reference","candidate"):
        parser.add_argument(arg,type=Path)
    args=parser.parse_args()
    keys=keys_for_check(args.table_root/"tables")
    digest=hashlib.sha256(("\n".join(keys)+"\n").encode()).hexdigest()
    if digest!="3d2a4b38b6f42069bbeedcce06aa6c32994057bb230053784e98a412b2865a6e":
        raise ValueError("네 표 스냅샷과 선정한 검산 차분 지문이 다릅니다")
    paths=[args.table_root/"charts"/(k+".bms") for k in keys]
    if any(hashlib.md5(p.read_bytes()).hexdigest()!=p.stem for p in paths):
        raise ValueError("원본 BMS가 MD5에 대응하지 않습니다")
    data="".join(f"0\t{p.resolve()}\n" for p in paths)
    original=rows_from(args.reference,data)
    optimized=rows_from(args.candidate,data)
    if len(original)!=len(keys) or len(optimized)!=len(keys):
        raise ValueError("검산 입력을 전부 계산하지 못했습니다")
    changed=0
    for key,a,b in zip(keys,original,optimized,strict=True):
        if len(a)!=41 or len(b)!=41 or a[0]!=key or a[:3]!=b[:3] or a[39:]!=b[39:]:
            raise ValueError("차분·행·격자 호출 수가 다릅니다")
        for x,y in zip(a[3:39],b[3:39],strict=True):
            changed+=struct.pack("!d",float(x))!=struct.pack("!d",float(y))
    result=dict(charts=len(keys),double_values=36*len(keys),different_double_bits=changed,
                sample_calls=sum(int(r[39]) for r in original),sample_cache_hits=sum(int(r[40]) for r in original),
                selection_sha256=digest)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if changed:
        raise ValueError("반올림 전 64비트 값이 다릅니다")


if __name__=="__main__":
    main()
