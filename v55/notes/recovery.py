"""Measure the frozen candidates' ability to retain preceding hand fatigue.

This is an additional structural diagnosis of the locked feature bank. It
reuses v54's existing actual-second fixture, without new targets or fitting.
"""
import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]


def sha(raw):return hashlib.sha256(raw).hexdigest()


def save(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n")


def main(args):
    private=args.private.resolve();native=args.native.resolve()
    if private.is_relative_to(REPO):raise ValueError("Diagnostic features must remain outside Git")
    cpp=HERE/"recovery.cpp";binary=private/"recovery"
    specification={"schema":"v55-notes-additional-prefix-diagnosis-1",
        "recorded_before_measurement_utc":datetime.now(timezone.utc).isoformat(),
        "reason":"Frozen NOTES-only feature states may erase real preceding singles/JACK hand fatigue; parent code-review request, no new fit",
        "existing_fixture":"v54/notes/event_isolation.cpp source() actual-second rest generator",
        "bpms":[60,133,360],"layouts":["1234567","7654321","1357246","6427531","1324657","7564231"],
        "rest_seconds":[.5,1.5,4.,16.],"prefixes":["singles","jack"],"devices":["keyboard","controller"],
        "baseline_v54_comparisons":144,"baseline_v54_helper_evaluations":216,
        "feature_comparisons":288,"features_per_side":60,"new_fits":0,
        "frozen_features_sha256":sha((HERE/"features.hpp").read_bytes()),"test_code_sha256":sha(cpp.read_bytes()),
        "interpretation":"Near-prior physical recovery is separate from unrelated suffix independence; unchanged source rows and timestamps on each paired body"}
    save(HERE/"recovery-protocol.json",specification)
    flags=["c++","-std=c++17","-O2","-I",str(native/"LR2/chart_radar"),"-I",str(native/"dep/sqlite")]
    dep=subprocess.check_output([*flags,"-MM",str(cpp)],text=True)
    files=[Path(x).resolve() for x in shlex.split(dep.replace("\\\n"," ").split(":",1)[1])]
    before={str(p):sha(p.read_bytes()) for p in files}
    subprocess.run([*flags,str(cpp),"-l:libsqlite3.so.0","-o",str(binary)],check=True)
    if any(sha(p.read_bytes())!=before[str(p)] for p in files):raise ValueError("Compilation input changed")
    result=subprocess.run([str(binary)],capture_output=True,check=True)
    rows=[json.loads(line) for line in result.stdout.splitlines()]
    if len(rows)!=288:raise ValueError("Prefix diagnosis denominator differs")
    (private/"recovery-features.jsonl.gz").write_bytes(gzip.compress(result.stdout,mtime=0))
    save(HERE/"recovery-extraction.json",{"schema":"v55-notes-prefix-extraction-1",
        "conditions":len(rows),"raw_sha256":sha(result.stdout),
        "gzip_sha256":sha((private/"recovery-features.jsonl.gz").read_bytes()),
        "binary_sha256":sha(binary.read_bytes()),"source_protocol_sha256":sha((HERE/"recovery-protocol.json").read_bytes()),
        "compiler":subprocess.check_output(["c++","--version"],text=True).splitlines()[0],
        "inputs":{("native/"+p.relative_to(native).as_posix()) if p.is_relative_to(native) else
                  ("repository/"+p.relative_to(REPO).as_posix()):before[str(p)] for p in files},
        "new_fits":0,"native_helper_evaluations":216,"native_chart_measurements":0,
        "native_baseline_condition_pairs":144,"device_feature_pairs":288})
    print(json.dumps({"conditions":len(rows),"new_fits":0,"native_helper_evaluations":216}),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("native",type=Path);p.add_argument("private",type=Path)
    main(p.parse_args())
