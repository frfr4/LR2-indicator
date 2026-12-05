"""Extract fixed v54 clocks and a real/synthetic six-layout, two-device matrix."""
import argparse
from concurrent.futures import ThreadPoolExecutor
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
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n")


def main(args):
    private=args.private.resolve();native=args.native.resolve()
    if private.is_relative_to(REPO):raise ValueError("Private extraction must remain outside Git")
    private.mkdir(parents=True,exist_ok=True)
    binary=private/"extract";cpp=HERE/"extract.cpp"
    flags=["c++","-std=c++17","-O2","-I",str(native/"LR2/chart_radar"),"-I",str(native/"dep/sqlite")]
    dependencies=subprocess.check_output([*flags,"-MM",str(cpp)],text=True)
    files=[Path(x).resolve() for x in shlex.split(dependencies.replace("\\\n"," ").split(":",1)[1])]
    before={str(p):sha(p.read_bytes()) for p in files}
    subprocess.run([*flags,str(cpp),"-l:libsqlite3.so.0","-o",str(binary)],check=True)
    if any(sha(p.read_bytes())!=before[str(p)] for p in files):raise ValueError("Compilation input changed")
    build={"binary_sha256":sha(binary.read_bytes()),"compiler":subprocess.check_output(["c++","--version"],text=True).splitlines()[0],
           "inputs":{("native/"+p.relative_to(native).as_posix()) if p.is_relative_to(native) else
                     ("repository/"+p.relative_to(REPO).as_posix()):before[str(p)] for p in files}}
    save(HERE/"build.json",build)
    print(json.dumps({"compiled":True}),flush=True)
    evidence=json.loads((REPO/"v55/notes/evidence.json").read_text())
    clock=args.clocks.read_bytes()
    if sha(clock)!=evidence["clock_sha256"]:raise ValueError("Original clock fingerprint changed")
    result=subprocess.run([str(binary),"--clock"],input=clock,capture_output=True,check=True)
    clocks=[json.loads(line) for line in result.stdout.splitlines()]
    if len(clocks)!=2*2835:raise ValueError("Clock extraction is incomplete")
    (private/"clock-features.jsonl.gz").write_bytes(gzip.compress(result.stdout,mtime=0))
    print(json.dumps({"clock_feature_rows":len(clocks),"ready_for_fit":True}),flush=True)
    representatives=json.loads((REPO/"v55/notes/representatives.json").read_text())["originals"]
    jobs=[{"kind":"representative","id":r["md5"],"path":args.old_private/"charts"/(r["md5"]+".bms"),"md5":r["md5"],"sha256":r["sha256"]} for r in representatives]
    seeds=json.loads((REPO/"v55/gauge/representatives.json").read_text())
    wanted={"87b137ad26eb67ffd0c171d7b2f5a245","5beb02468f70abc4a7ffcd8e0736bbe4","8bd56cf7937a7d812d1f8428e40eed13"}
    for md in sorted(wanted):
        path=args.gauge_originals/(md+".bms");raw=path.read_bytes()
        jobs.append({"kind":"current_motion_seed","id":md,"path":path,"md5":md,"sha256":sha(raw)})
    controls=json.loads(args.controls.read_text())["charts"]
    selected=[r for r in controls if float(r["bpm"])==133 and r["order"]=="1234567"]
    if len(selected)!=20:raise ValueError("Existing 20 physical controls not found")
    for r in selected:
        path=Path(r["path"])
        if not path.is_absolute():path=args.controls.parent/path
        jobs.append({"kind":"synthetic","id":r["pattern"],"path":path,"md5":r["md5"],"sha256":r["sha256"]})
    def one(job):
        raw=job["path"].read_bytes()
        if hashlib.md5(raw).hexdigest()!=job["md5"] or sha(raw)!=job["sha256"]:raise ValueError("Matrix original changed")
        result=subprocess.run([str(binary),"--matrix","--native",str(job["path"])],capture_output=True,check=True)
        rows=[dict(json.loads(line),case=job["id"],kind=job["kind"]) for line in result.stdout.splitlines()]
        if len(rows)!=36:raise ValueError("Incomplete matrix condition set")
        return rows
    matrix=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for i,rows in enumerate(pool.map(one,jobs),1):
            matrix.extend(rows)
            print(json.dumps({"native_matrix_originals_completed":i,"total":len(jobs)}),flush=True)
    matrix_raw="".join(json.dumps(r,separators=(",",":"),allow_nan=False)+"\n" for r in matrix).encode()
    (private/"matrix-features.jsonl.gz").write_bytes(gzip.compress(matrix_raw,mtime=0))
    report={"schema":"v56-notes-extraction-1","clock_charts":2835,"clock_feature_rows":len(clocks),
        "matrix_originals":len(jobs),"legacy_control_originals":8,"current_motion_seeds":3,"synthetic_originals":20,
        "matrix_feature_conditions":len(matrix),"native_matrix_measurements":len(jobs)*18,
        "features_per_condition":64,"layouts":6,"devices":2,"rates":[.98,1.,1.02],
        "clock_features_raw_sha256":sha(gzip.decompress((private/"clock-features.jsonl.gz").read_bytes())),
        "matrix_features_raw_sha256":sha(matrix_raw),"binary_sha256":build["binary_sha256"],
        "new_model_fits":0,"new_human_evaluations":0,"product_files_changed":False}
    save(HERE/"extraction.json",report)
    print(json.dumps(report,indent=2),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("native",type=Path);p.add_argument("private",type=Path)
    p.add_argument("clocks",type=Path);p.add_argument("controls",type=Path);p.add_argument("old_private",type=Path);p.add_argument("gauge_originals",type=Path)
    main(p.parse_args())
