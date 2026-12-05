"""Saved model replay through C++ and the real decoded v54 display path."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import numpy as np
from metrics import TARGETS,PRESERVED,predictions

HERE=Path(__file__).resolve().parent


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path,value):
    if path.exists():raise ValueError("Refusing to replace a native replay result")
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)+"\n")


def main(args):
    private=args.private.resolve();native=args.native.resolve();repo=args.repo.resolve()
    binary=private/"native_replay"
    if args.build:
        cpp=HERE/"native_replay.cpp"
        flags=["c++","-std=c++17","-O2","-I",str(native/"LR2/chart_radar"),"-I",str(native/"dep/sqlite")]
        text=subprocess.check_output([*flags,"-MM",str(cpp)],text=True)
        files=[Path(p).resolve() for p in shlex.split(text.replace("\\\n"," ").split(":",1)[1])]
        before={str(p):sha(p) for p in files}
        subprocess.run([*flags,str(cpp),"-l:libsqlite3.so.0","-o",str(binary)],check=True)
        if any(sha(p)!=before[str(p)] for p in files):raise ValueError("Native source changed during compile")
        save(repo/"v57/model/native-build.json",{"binary_sha256":sha(binary),"windows_build":False,
            "sources":{("native/"+p.relative_to(native).as_posix()) if p.is_relative_to(native) else
                       ("repository/"+p.relative_to(repo).as_posix()):before[str(p)] for p in files}})
        print(json.dumps({"native_replay_compiled":True}),flush=True)
        return
    if args.round is None:raise ValueError("Provide a completed round")
    rd=private/"rounds"/args.round;fit=json.loads((rd/"fit-full.json").read_text());beta=np.array(fit["coefficients"])
    build=json.loads((repo/"v57/model/native-build.json").read_text())
    if sha(binary)!=build["binary_sha256"]:raise ValueError("Native replay binary changed")
    coefficient=rd/"native-coefficients.txt"
    if coefficient.exists():raise ValueError("Native coefficient replay already prepared")
    coefficient.write_text(" ".join(format(x,".17g") for x in beta)+"\n")
    rows=[json.loads(line) for line in gzip.open(private/"basis.jsonl.gz","rt")]
    data="".join(r["id"]+" "+" ".join(format(x,".17g") for x in r["features"])+"\n" for r in rows)
    proc=subprocess.run([str(binary),str(coefficient),"--basis"],input=data,text=True,capture_output=True,check=True)
    result={p[0]:np.array(list(map(float,p[1:]))) for line in proc.stdout.splitlines() if (p:=line.split())}
    if len(result)!=2835:raise ValueError("Incomplete C++ coefficient replay")
    x=np.array([r["features"] for r in rows]);py,raw=predictions(np.zeros((len(rows),8)),x,beta)
    cpp=np.array([result[r["id"]] for r in rows]);rawdiff=float(np.max(np.abs(raw-cpp[:,:3])))
    centsdiff=int(np.count_nonzero(py[:,TARGETS]!=cpp[:,3:]))
    (rd/"native-basis.tsv.gz").write_bytes(gzip.compress(proc.stdout.encode(),mtime=0))
    controls=json.loads((private/"controls.json").read_text());paths=controls["native_original_paths"]
    observations=[]
    for path in paths:
        actual=Path(path)
        if hashlib.md5(actual.read_bytes()).hexdigest()!=actual.stem:raise ValueError("Native original MD5 mismatch")
        out=subprocess.run([str(binary),str(coefficient),str(actual)],capture_output=True,text=True,check=True)
        observations.extend(json.loads(line) for line in out.stdout.splitlines())
    if len(observations)!=len(paths)*18:raise ValueError("Incomplete decoded-native replay")
    save(rd/"native-product-path.json",observations)
    base=np.array([r["baseline"] for r in observations]);candidate=np.array([r["candidate"] for r in observations]);f=np.array([r["features8"] for r in observations])
    pscore,praw=predictions(base,f,beta)
    other=int(np.count_nonzero(base[:,PRESERVED]!=candidate[:,PRESERVED]))
    displaydiff=int(np.count_nonzero(pscore!=candidate));nativeraw=float(np.max(np.abs(praw-np.array([r["raw_JCT"] for r in observations]))))
    lampdiff=sum(r["lamps_before"]!=r["lamps_after"] for r in observations)
    report={"schema":"v57-joint-native-replay-1","round":args.round,"coefficient_checkpoint_sha256":sha(rd/"fit-full.json"),
            "binary_sha256":sha(binary),"clock_coefficient_replay_charts":2835,"CXX_Python_raw_max_abs_error":rawdiff,
            "CXX_Python_cent_mismatches":centsdiff,"decoded_originals":len(paths),"native_conditions":len(observations),
            "layouts":6,"rates":[.98,1.,1.02],"native_five_protected_axis_mismatches":other,
            "native_gauge_display_mismatches":lampdiff,"native_CXX_Python_cent_mismatches":displaydiff,
            "native_CXX_Python_raw_max_abs_error":nativeraw,"product_edits":0,"candidate_fits":0,
            "five_other_axes_copied_by_native_wrapper":True,
            "whole_catalogue_BMS_decode_replayed":False,
            "passed":rawdiff<=1.e-9 and centsdiff==0 and other==0 and lampdiff==0 and displaydiff==0 and nativeraw<=1.e-9}
    save(repo/"v57/model/rounds"/args.round/"native-replay.json",report)
    print(json.dumps(report),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("private",type=Path);p.add_argument("native",type=Path);p.add_argument("repo",type=Path)
    p.add_argument("--build",action="store_true");p.add_argument("--round")
    main(p.parse_args())
