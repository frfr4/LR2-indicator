"""Evaluate selected public originals through S and installed v54 native code.

Inputs were selected after observing catalog changes. This is a regression and
causal-path diagnostic, not a held-out human-difficulty evaluation. No fitting.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
CLOCK_SHA="848c728013b5b0f68ad28441b5f2fd6fec9ed45def059985c06bcec74b8670a7"
FROZEN_NOTES="bd4c22222dce63f42a4dcdadbb07d4dd59ee897a9927f99c1e74dcf7c0439234"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n")


def build(source,binary,runtime):
    flags=["c++","-std=c++17","-O2","-I",str(source/"LR2/chart_radar"),
           "-I",str(source/"dep/sqlite")]
    if runtime:
        flags.append("-DV54_RUNTIME")
    cpp=HERE/"probe.cpp"
    dep=subprocess.check_output([*flags,"-MM",str(cpp)],text=True)
    paths=[Path(p).resolve() for p in shlex.split(dep.replace("\\\n"," ").split(":",1)[1])]
    before={str(p):sha(p.read_bytes()) for p in paths}
    binary.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run([*flags,str(cpp),"-l:libsqlite3.so.0","-o",str(binary)],check=True)
    if any(sha(p.read_bytes())!=before[str(p)] for p in paths):
        raise ValueError("A compile dependency changed during build")
    inputs={}
    for p in paths:
        key=("native/"+p.relative_to(source).as_posix()) if p.is_relative_to(source) else ("repository/"+p.relative_to(REPO).as_posix())
        inputs[key]=before[str(p)]
    return {"compiler":subprocess.check_output(["c++","--version"],text=True).splitlines()[0],
            "binary_sha256":sha(binary.read_bytes()),"inputs":dict(sorted(inputs.items()))}


def catalog(path):
    return {r[0]:r for line in gzip.decompress(path.read_bytes()).decode().splitlines()
            if (r:=line.split("\t"))}


def packed(path,rows):
    raw="".join(json.dumps(row,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n" for row in rows).encode()
    compressed=gzip.compress(raw,compresslevel=9,mtime=0)
    path.write_bytes(compressed)
    return {"rows":len(rows),"raw_sha256":sha(raw),"gzip_sha256":sha(compressed),
            "raw_bytes":len(raw),"gzip_bytes":len(compressed)}


def main(args):
    private=args.private.resolve()
    if private.is_relative_to(REPO):
        raise ValueError("Originals and raw clock inputs must stay outside Git")
    baseline,installed=args.baseline.resolve(),args.installed.resolve()
    sources=json.loads((HERE/"sources.json").read_text())
    charts=sources["charts"]
    for row in charts:
        raw=(private/(row["md5"]+".bms")).read_bytes()
        if hashlib.md5(raw).hexdigest()!=row["md5"] or sha(raw)!=row["sha256"]:
            raise ValueError("Restored original changed")
    for path in (HERE.parent/"notes_display.hpp",installed/"LR2/chart_radar/notes_display.hpp"):
        if sha(path.read_bytes())!=FROZEN_NOTES:
            raise ValueError("Production NOTES header no longer matches evaluated frozen input")
    build_info={}
    binaries={}
    for name,source,runtime in (("S",baseline,False),("v54",installed,True)):
        binaries[name]=private/"tools"/(name+"-probe")
        build_info[name]=build(source,binaries[name],runtime)
        print(json.dumps({"compiled":name}),flush=True)
    write(HERE/"build.json",build_info)
    jobs=[(name,row) for name in binaries for row in charts]
    def execute(job):
        name,row=job
        result=subprocess.run([str(binaries[name]),"--matrix",str(private/(row["md5"]+".bms"))],
                              capture_output=True,text=True,check=True)
        rows=[json.loads(line) for line in result.stdout.splitlines()]
        if len(rows)!=18:
            raise ValueError("Incomplete original/layout/speed matrix")
        (private/(name+"-"+row["md5"]+".jsonl")).write_text(result.stdout)
        return name,rows
    measured={name:[] for name in binaries}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for i,(name,rows) in enumerate(pool.map(execute,jobs),1):
            measured[name].extend(rows)
            print(json.dumps({"native_processes_completed":i,"total":len(jobs)}),flush=True)
    artifact={}
    for name,rows in measured.items():
        artifact[name]=packed(HERE/(name+"-conditions.jsonl.gz"),rows)
    old=catalog(REPO/"v53/fingering/results/charts-v53s.tsv.gz")
    new=catalog(REPO/"v54/results/charts-v54.tsv.gz")
    bykey={name:{(r["md5"],r["layout"],r["rate"]):r for r in rows} for name,rows in measured.items()}
    mismatch=[]
    for key,b in bykey["v54"].items():
        a=bykey["S"][key]
        for field in ("flow_original","lamps","heads","total","rank"):
            if a[field]!=b[field]:
                mismatch.append({"key":key,"field":field})
        if a["stages"]["original"]!=b["stages"]["original"]:
            mismatch.append({"key":key,"field":"original_NOTES_path"})
        for j in (1,2,4,5,6,7):
            if a["scores"][j]!=b["scores"][j]:
                mismatch.append({"key":key,"field":"unchanged_axis_"+str(j)})
    originals=[]
    for source in charts:
        md=source["md5"]
        item={"md5":md,"title":source["title"]}
        for name,table in (("S",old),("v54",new)):
            value=bykey[name][md,"1234567",1.]
            expected=[float(x) for x in table[md][1:9]]
            if value["scores"]!=expected:
                mismatch.append({"key":[md,"1234567",1.],"field":name+"_native_catalog",
                                 "native":value["scores"],"catalog":expected})
            item[name]=value["scores"][0]
        b=bykey["v54"][md,"1234567",1.]
        item["stages"]=b["stages"]
        item["support"]=b["support"]
        originals.append(item)

    # Re-use only binaries whose build fingerprints were recorded by the full
    # catalog replay. The selected input lines retain the exact pinned bytes.
    raw_clocks=args.clocks.read_bytes()
    if sha(raw_clocks)!=CLOCK_SHA:
        raise ValueError("Pinned original onset clock input changed")
    ids={r["md5"] for r in charts}
    selected=b"".join(line for line in raw_clocks.splitlines(keepends=True) if line.split(None,1)[0].decode() in ids)
    if len(selected.splitlines())!=len(ids):
        raise ValueError("Selected original clocks are incomplete")
    (private/"selected.clocks").write_bytes(selected)
    catalog_info=json.loads((REPO/"v54/results/catalog-verification.json").read_text())
    clock_scores={}
    for name,binary in (("S",args.baseline_clock),("v54",args.runtime_clock)):
        if sha(binary.read_bytes())!=catalog_info["build"][name]["binary_sha256"]:
            raise ValueError("Clock replay executable differs from catalog build")
        result=subprocess.run([str(binary)],input=selected,capture_output=True,check=True)
        clock_scores[name]={r[0]:[float(x) for x in r[1:]] for line in result.stdout.decode().splitlines() if (r:=line.split("\t"))}
        for md,value in clock_scores[name].items():
            native=bykey[name][md,"1234567",1.]
            stage="load" if name=="v54" else "original"
            if [native["scores"][0],native["scores"][3]]!=[value[1],value[3]]:
                mismatch.append({"key":[md,"1234567",1.],"field":name+"_native_clock"})
    write(HERE/"clock-scores.json",clock_scores)
    speed={}
    for name in ("S","v54"):
        pairs=[]
        for md in ids:
            for layout in ("1234567","7654321","1357246","6427531","1324657","7564231"):
                rows=[bykey[name][md,layout,rate] for rate in (.98,1.,1.02)]
                for a,b in zip(rows,rows[1:]):
                    stage="load" if name=="v54" else "original"
                    av=a["stages"][stage]["unrounded"];bv=b["stages"][stage]["unrounded"]
                    pair={"md5":md,"layout":layout,"rate_from":a["rate"],"rate_to":b["rate"],
                          "jack_effort_step":b["jack_effort"]-a["jack_effort"],
                          "jack_unrounded_step":b["jack_unrounded"]-a["jack_unrounded"],
                          "notes_unrounded_step":bv-av,"notes_relative_step":(bv-av)/av if av else None}
                    if name=="v54":
                        pair["group_count_step"]=b["support"]["groups"]-a["support"]["groups"]
                        pair["selected_group_count_step"]=b["support"]["selected_groups"]-a["support"]["selected_groups"]
                    pairs.append(pair)
        speed[name]={"pairs":pairs,"adjacent_pairs":len(pairs),
                     "jack_effort_decreases":sum(r["jack_effort_step"]< -1.e-10 for r in pairs),
                     "jack_unrounded_decreases":sum(r["jack_unrounded_step"]< -1.e-10 for r in pairs),
                     "notes_unrounded_decreases":sum(r["notes_unrounded_step"]< -1.e-10 for r in pairs),
                     "notes_maximum_relative_step":max(r["notes_relative_step"] for r in pairs),
                     "notes_minimum_relative_step":min(r["notes_relative_step"] for r in pairs)}
    write(HERE/"speed.json",speed)
    write(HERE/"decomposition.json",{
        "stage_order":["original","assist","pressure","unit","load"],
        "interpretation":"Sequential coordinate substitutions, order dependent; no additive causal independence assumed",
        "originals":originals})
    result={"schema":"v54-posthoc-outlier-native-regression-1","unique_charts":len(charts),
            "selection":"post-hoc completed catalog extremes","new_human_validation":False,"actual_fits":0,
            "layouts":6,"rates":[.98,1.,1.02],"conditions_per_native_version":108,
            "frozen_notes_sha256":FROZEN_NOTES,"artifacts":artifact,
            "clock_input_sha256":CLOCK_SHA,"selected_clock_sha256":sha(selected),
            "native_catalog_and_clock_original_conditions":len(charts)*2,
            "mismatches":mismatch,
            "speed":{name:{k:v for k,v in data.items() if k!="pairs"} for name,data in speed.items()},
            "source_sha256":sha((HERE/"sources.json").read_bytes()),
            "probe_sha256":sha((HERE/"probe.cpp").read_bytes()),
            "runner_sha256":sha(Path(__file__).read_bytes())}
    write(HERE/"verification.json",result)
    print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
    if mismatch:
        raise ValueError("Native parity mismatch; inspect regression report")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline",type=Path)
    parser.add_argument("installed",type=Path)
    parser.add_argument("clocks",type=Path)
    parser.add_argument("private",type=Path)
    parser.add_argument("baseline_clock",type=Path)
    parser.add_argument("runtime_clock",type=Path)
    parser.add_argument("--workers",type=int,default=3,choices=range(1,5))
    main(parser.parse_args())
