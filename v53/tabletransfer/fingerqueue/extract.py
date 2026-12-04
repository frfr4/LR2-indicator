"""S와 같은 BMS 시드로 타건을 계산해 체크섬별 32개 묶음을 재개한다."""
import argparse
import fcntl
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract(private, source):
    destination = private / "fingerqueue-20261204"
    destination.mkdir(exist_ok=True)
    native = private / "repro/run/native_s.tsv"
    ids = [line.split()[0] for line in native.read_text().splitlines()]
    folders = ["tabletransfer/charts", "identifiability-sources/charts", "identifiability-sources/external"]
    paths = [next(p for folder in folders if (p := private / folder / (k + ".bms")).is_file()) for k in ids]
    digests = []
    for k, p in zip(ids, paths, strict=True):
        data = p.read_bytes()
        if hashlib.md5(data).hexdigest() != k:
            raise ValueError("원본 MD5 불일치")
        digests.append(hashlib.sha256(data).hexdigest())
    if len(set(ids)) != 2835:
        raise ValueError("대상 변경")
    exe = destination / "measure"
    headers = source / "LR2/chart_radar"
    with tempfile.TemporaryDirectory(dir=destination) as tmp:
        compiled = Path(tmp) / "measure"
        subprocess.run(["c++","-std=c++17","-O3","-I"+str(headers),"-I"+str(source/"dep/sqlite"),
                        str(HERE/"measure.cpp"),"-l:libsqlite3.so.0","-o",str(compiled)],check=True)
        compiled.replace(exe)
    identity = dict(binary=sha(exe),measure=sha(HERE/"measure.cpp"),extract=sha(Path(__file__)),
                    catalog=sha(native),inputs=hashlib.sha256("".join(digests).encode()).hexdigest())
    sig = hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    cache = destination / "chunks" / sig
    cache.mkdir(exist_ok=True,parents=True)
    complete = destination / "features.tmp"
    header = None
    with complete.open("wb") as out:
        for i in range(0,len(ids),32):
            part = cache / f"{i}.tsv"
            if not part.exists():
                result = subprocess.check_output([exe], input="".join(str(p)+"\n" for p in paths[i:i+32]).encode())
                part.with_suffix(".tmp").write_bytes(result)
                part.with_suffix(".tmp").replace(part)
            lines = part.read_bytes().splitlines(keepends=True)
            if [line.split(b"\t",1)[0].decode() for line in lines[1:]] != ids[i:i+32]:
                raise ValueError("잘못된 묶음")
            if header is None:
                header = lines[0]
                out.write(header)
            if header != lines[0]:
                raise ValueError("특징 열 순서가 다릅니다")
            out.writelines(lines[1:])
    complete.replace(destination/"features.tsv")
    identity["features"] = sha(destination/"features.tsv")
    (destination/"features.json").write_text(json.dumps(identity,indent=2)+"\n")
    print("타건 특징",len(ids),sig,flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private",type=Path)
    parser.add_argument("source",type=Path)
    args = parser.parse_args()
    with (args.private/"fingerqueue.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        extract(args.private.resolve(),args.source.resolve())
