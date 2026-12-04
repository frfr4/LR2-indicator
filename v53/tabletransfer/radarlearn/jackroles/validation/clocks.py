"""6,420+768 실제 원본, 신규 및 과거 합성의 6배치·3배속 역할 특징을 계산한다."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"jackruns/validation"))
from speed import legacy_charts


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def table(path):
    with path.open(encoding="utf-8-sig",newline="") as stream:
        return list(csv.DictReader(stream,delimiter="\t"))


def paths_for(private):
    work=private/"jackroles-20261204/validation"
    originals={r["md5"] for r in table(private/"radarlearn-20261204/data/charts.tsv")}
    paths={}
    for part in ("tabletransfer/charts","identifiability-sources/charts","identifiability-sources/external"):
        for f in (private/part).glob("*.bms"):
            if f.stem in originals:
                paths.setdefault(f.stem,f)
    ext=private/"radarlearn-20261204/data/external"
    outside={r["md5"]:ext/r["bms"] for r in table(ext/"physical-relative.tsv")}
    controls={f.stem:f for f in (work/"charts").glob("*.bms")}
    legacy,patterns,bpms=legacy_charts(work/"legacy")
    assert len(paths)==len(originals)==6420 and len(outside)==768
    paths.update(outside)
    paths.update(controls)
    paths.update({k:work/"legacy/charts"/(k+".bms") for k in legacy.values()})
    return paths, originals, set(outside), set(controls), legacy,patterns,bpms


def compute(private, version):
    work=private/"jackroles-20261204/validation"
    run=work/version
    run.mkdir(parents=True, exist_ok=True)
    exe=run/"sweep"
    paths,original,external,cases,legacy,patterns,bpms=paths_for(private)
    keys=sorted(paths)
    folder=work/"sweep-cache"/sha(exe)
    folder.mkdir(parents=True,exist_ok=True)
    chunks=[]
    for i in range(0,len(keys),64):
        block=keys[i:i+64]
        for k in block:
            if hashlib.md5(paths[k].read_bytes()).hexdigest()!=k:
                raise ValueError("원본 MD5 불일치")
        digest=hashlib.sha256(" ".join(block).encode()).hexdigest()
        target=folder/(digest+".tsv.gz")
        if not target.exists():
            packet="".join(str(paths[k])+"\n" for k in block)
            data=subprocess.check_output([exe],input=packet.encode())
            tmp=target.with_suffix(".tmp")
            tmp.write_bytes(gzip.compress(data,mtime=0))
            tmp.replace(target)
        lines=gzip.decompress(target.read_bytes()).decode().splitlines()
        mds=[line.split("\t",1)[0] for line in lines]
        assert mds==block
        matrix=np.array([np.fromstring(line.split("\t",1)[1],sep="\t") for line in lines])
        assert matrix.shape==(len(block),56) and np.isfinite(matrix).all()
        chunks.append(matrix)
    matrix=np.vstack(chunks)
    dest=run/"features-at-speed.npz"
    temp=dest.with_suffix(".tmp.npz")
    np.savez_compressed(temp,md5=np.array(keys),features=matrix[:,:54].reshape(-1,6,3,3),
                        classification_changes=matrix[:,54].astype(int),max_relative_error=matrix[:,55])
    temp.replace(dest)
    packet="".join(str(paths[k])+"\n" for k in sorted(cases))
    details=subprocess.check_output([exe,"--controls"],input=packet.encode())
    (run/"condition-layouts.tsv.gz").write_bytes(gzip.compress(details,mtime=0))
    report=dict(all_charts=len(keys),real=len(original),external=len(external),synthetic=len(cases),
                legacy=len(set(legacy.values())),changes=int(matrix[:,54].sum()),max_relative=float(matrix[:,55].max()),
                executable_sha256=sha(exe),costs_sha256=sha(dest),synthetic_detail_sha256=sha(run/"condition-layouts.tsv.gz"))
    (run/"clocks.json").write_text(json.dumps(report,indent=2)+"\n")
    print(report,flush=True)


if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("private",type=Path)
    a.add_argument("--version",required=True,choices=["v1","v2"])
    args=a.parse_args()
    compute(args.private.resolve(), args.version)
