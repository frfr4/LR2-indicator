"""Confirm source-probe dependencies match the previous adopted native snapshot."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main(args):
    previous=REPO / "v55/corrections/20261206/hard-poor/results.json"
    expected=json.loads(previous.read_text())["native_header_sha256"]
    command=["g++","-std=c++17","-I",str(args.native / "LR2/chart_radar"),"-MM",str(HERE / "source.cpp")]
    dependencies=subprocess.check_output(command,text=True)
    paths=[Path(p).resolve() for p in shlex.split(dependencies.replace("\\\n"," ").split(":",1)[1])]
    native={str(p.relative_to(args.native)):sha(p) for p in paths if p.is_relative_to(args.native)}
    for relative,digest in native.items():
        if expected.get(relative)!=digest:raise ValueError("Adopted header mismatch: "+relative)
    result=dict(schema="v56-motion-native-source-fingerprint-1",headers=len(native),
        adopted_header_sha256=native,previous_native_snapshot_sha256=sha(previous),
        source_sha256=sha(HERE / "source.cpp"),checker_sha256=sha(Path(__file__)),
        all_dependencies_match_adopted_snapshot=True,new_fits=0,product_changes=0,
        scope="Dependency fingerprint check after extraction, against the recorded unchanged adopted runtime snapshot. No native build or candidate integration claimed.")
    (HERE / "native-input-check.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print(json.dumps({k:result[k] for k in ("headers","all_dependencies_match_adopted_snapshot")}))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("native",type=lambda x:Path(x).resolve());main(p.parse_args())
