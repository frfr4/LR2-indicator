"""Compile and extract the exact deployed eight-term basis, without fitting."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import time

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]


def sha(raw):return hashlib.sha256(raw).hexdigest()


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    raw=(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)+"\n").encode()
    if path.exists() and path.read_bytes()!=raw:raise ValueError("Frozen extraction output changed: "+str(path))
    path.write_bytes(raw)


def main(args):
    private=args.private.resolve();native=args.native.resolve()
    if private.is_relative_to(REPO):raise ValueError("Private extraction must remain outside Git")
    private.mkdir(parents=True,exist_ok=True)
    inputs=json.loads((private/"inputs.json").read_text())
    raw=args.clocks.read_bytes()
    if sha(raw)!=inputs["source_sha256"]["original_clocks"]:raise ValueError("Clock source changed")
    binary=private/"extract";cpp=HERE/"extract.cpp"
    flags=["c++","-std=c++17","-O2","-I",str(native/"LR2/chart_radar"),"-I",str(native/"dep/sqlite")]
    dependencies=subprocess.check_output([*flags,"-MM",str(cpp)],text=True)
    files=[Path(x).resolve() for x in shlex.split(dependencies.replace("\\\n"," ").split(":",1)[1])]
    before={str(p):sha(p.read_bytes()) for p in files}
    subprocess.run([*flags,str(cpp),"-l:libsqlite3.so.0","-o",str(binary)],check=True)
    if any(sha(p.read_bytes())!=before[str(p)] for p in files):raise ValueError("Compilation source changed")
    build={"binary_sha256":sha(binary.read_bytes()),"compiler":subprocess.check_output(["c++","--version"],text=True).splitlines()[0],
           "inputs":{("native/"+p.relative_to(native).as_posix()) if p.is_relative_to(native) else
                     ("repository/"+p.relative_to(REPO).as_posix()):before[str(p)] for p in files},
           "native_source":"deployed v54", "windows_build":False, "candidate_fits":0}
    save(HERE/"build.json",build)
    print(json.dumps({"compiled":True}),flush=True)
    lines=raw.splitlines(keepends=True)
    chunks=[b"".join(lines[i::args.workers]) for i in range(args.workers)]
    def run(item):
        i,chunk=item
        out=private/("clock-part-%d.jsonl"%i);log=private/("clock-part-%d.log"%i)
        with out.open("wb") as f,log.open("wb") as e:
            subprocess.run([str(binary)],input=chunk,stdout=f,stderr=e,check=True)
        print(json.dumps({"completed_clock_chunk":i,"charts":len(chunk.splitlines())}),flush=True)
        return out.read_bytes().splitlines()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        output=[line for part in pool.map(run,enumerate(chunks)) for line in part]
    rows=[json.loads(line) for line in output]
    if len(rows)!=2835 or {r["id"] for r in rows}!=set(inputs["all_clock_ids"]):raise ValueError("Incomplete extraction")
    encoded=b"\n".join(sorted(output))+b"\n"
    (private/"basis.jsonl.gz").write_bytes(gzip.compress(encoded,mtime=0))
    reconstruction=max(abs(r["basis_target_raw"][k]-r["native_raw_six"][j]) for r in rows for k,j in enumerate((3,4,1)))
    cols=(0,1,2,3,4,6)
    mismatches={str(j):[] for j in cols}
    for r in rows:
        if r["id"] not in inputs["catalogue2640"]:continue
        expected=inputs["catalogue2640"][r["id"]]
        for k,j in enumerate(cols):
            if abs(r["native_display_six"][k]-expected[j])>1.e-9:
                mismatches[str(j)].append({"md5":r["id"],"native":r["native_display_six"][k],"catalogue":expected[j]})
    save(private/"baseline-mismatches.json",mismatches)
    summary={"schema":"v57-native-basis-extraction-1","clock_charts":len(rows),"features":8,
             "basis_raw_sha256":sha(encoded),"private_inputs_sha256":sha((private/"inputs.json").read_bytes()),
             "native_build_sha256":sha((HERE/"build.json").read_bytes()),
             "max_native_basis_reconstruction_error":reconstruction,
             "catalogue2640_display_mismatch_counts":{j:len(v) for j,v in mismatches.items()},
             "target_basis_exact_native":reconstruction<=1.e-9,
             "old144_fresh_native_clock_charts":144,"baseline_unchanged_axes_from_native_clock":list(cols),
             "STAMINA_SOFLAN_not_reconstructed_from_clock_only":True,
             "actual_candidate_fits":0,"original_product_files_changed":False}
    save(HERE/"extraction.json",summary)
    print(json.dumps(summary,indent=2),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("native",type=Path);p.add_argument("private",type=Path);p.add_argument("clocks",type=Path)
    p.add_argument("--workers",type=int,default=3)
    main(p.parse_args())
