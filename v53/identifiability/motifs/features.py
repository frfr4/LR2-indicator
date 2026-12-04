"""고정 입력 체크섬과 필터로 시간열 특징을 생성한다. 재사용 파일은 비공개 저장소에 둔다."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import numpy as np

HERE = Path(__file__).resolve().parent
SOURCE = HERE/"extract.cpp"
PROTOCOL = HERE/"protocol.json"
SHA_PROTOCOL = "8e4674c046e2415533811bd72f841e3e74fdbb5cdf793e11b90971503aa9c33f"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def bank(spec):
    rng = np.random.default_rng(spec["kernel_seed"])
    lines = []
    for k in range(spec["kernels"]):
        n = int(rng.choice(spec["lengths"]))
        lane, speed = rng.standard_normal((2,8))
        taps = rng.standard_normal(n)
        taps -= taps.mean()
        params = [n,spec["dilations"][k%len(spec["dilations"])],rng.uniform(-1.,1.),
                  *(lane/np.linalg.norm(lane)),*(speed/np.linalg.norm(speed)),*(taps/np.linalg.norm(taps))]
        lines.append(" ".join(map(str,params)))
    return ("\n".join(lines)+"\n").encode()


def load_features(clocks, scratch):
    spec = json.loads(PROTOCOL.read_text())
    if sha(PROTOCOL)!=SHA_PROTOCOL or sha(clocks)!=spec["clock_sha256"]:
        raise ValueError("고정 규약 또는 타건열 SHA-256 불일치")
    kernels = bank(spec)
    identity = hashlib.sha256(kernels+SOURCE.read_bytes()+Path(__file__).read_bytes()+PROTOCOL.read_bytes()).hexdigest()
    place = scratch / identity
    place.mkdir(parents=True,mode=0o700,exist_ok=True)
    cache = place/"features.npz"
    if not cache.exists():
        with tempfile.TemporaryDirectory(dir=place) as tmp:
            work=Path(tmp)
            (work/"bank.txt").write_bytes(kernels)
            subprocess.run(["c++","-std=c++17","-O3",str(SOURCE),"-o",work/"extract"],check=True)
            with clocks.open("rb") as inp, (work/"vectors.tsv").open("wb") as out:
                subprocess.run([work/"extract",work/"bank.txt",str(spec["shuffle_seed"])],stdin=inp,stdout=out,check=True)
            table=work/"vectors.tsv"
            ids=np.loadtxt(table,usecols=0,dtype=str)
            width=5+4*spec["kernels"]
            x=np.loadtxt(table,usecols=range(1,1+width*2)).reshape(-1,2,width)
            if len(set(ids))!=2835 or not np.isfinite(x).all() or not np.array_equal(x[:,0,:5],x[:,1,:5]):
                raise ValueError("전체 입력 수·집계 불변성·유한성 검사 실패")
            with (work/"features.npz").open("wb") as output:
                np.savez_compressed(output,ids=ids,features=x)
            os.replace(work/"features.npz",cache)
    with np.load(cache,allow_pickle=False) as f:
        return f["ids"],f["features"],identity
