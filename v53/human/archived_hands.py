"""Reuse original replay examples from the 12 verified measurement archives for a new hand trace."""
import argparse
import concurrent.futures
import hashlib
import io
import json
import re
import subprocess
import urllib.request
from pathlib import Path
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent


def samples(item, cache):
    path=cache/(str(item["id"])+".zip")
    if path.exists():
        data=path.read_bytes()
    else:
        url="https://nightly.link/frfr4/LR2-indicator/actions/artifacts/"+str(item["id"])+".zip"
        req=urllib.request.Request(url,headers={"User-Agent":"OpenLR2 motion study"})
        with urllib.request.urlopen(req,timeout=45) as response:data=response.read()
    if "sha256:"+hashlib.sha256(data).hexdigest()!=item["digest"]:
        raise ValueError("archive digest mismatch "+str(item["id"]))
    if not path.exists():path.write_bytes(data)
    result={}
    with ZipFile(io.BytesIO(data)) as outer, ZipFile(io.BytesIO(outer.read("replay-inputs.zip"))) as archive:
        for name in archive.namelist():
            if not re.fullmatch("[0-9a-f]{32}\\.bms",name):raise ValueError(name)
            bms=archive.read(name)
            if hashlib.md5(bms).hexdigest()!=name[:-4]:raise ValueError("BMS content mismatch "+name)
            result[name]=bms
    return result


def run(exe,work,out):
    manifest=json.loads((HERE.parent/"recovery/manifest.json").read_text())
    cache=work/"archives";charts=work/"charts"
    cache.mkdir(exist_ok=True,parents=True);charts.mkdir(exist_ok=True)
    items=[a for a in manifest["artifacts"] if a["name"].startswith("v53-physical-")]
    if len(items)!=12:raise ValueError("incomplete archive manifest")
    paths={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for batch in pool.map(lambda item:samples(item,cache),items):
            for name,content in batch.items():
                path=charts/name
                path.write_bytes(content)
                paths[name]=path
    with out.open("w",encoding="utf8") as handle:
        subprocess.run([str(exe.resolve()),*(str(paths[n]) for n in sorted(paths))],stdout=handle,check=True)
    print(len(paths),"verified original charts")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("exe","work","out"):p.add_argument(name,type=Path)
    args=p.parse_args();run(args.exe,args.work,args.out)
