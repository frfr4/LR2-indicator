"""Replay changed axes, verify S reproduction, and export only timed v54 rows.

The unchanged six axes, lamp values, and chart traits retain their exact existing
bytes. Original-clock replays must first reproduce both S changed-axis columns
for every chart being exported. Summary estimates never become timed rows here.
Raw onset input and individual replay intermediates remain outside the repo.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shlex
import subprocess

HERE=Path(__file__).resolve().parent
REPO=HERE.parent
CLOCK_SHA="848c728013b5b0f68ad28441b5f2fd6fec9ed45def059985c06bcec74b8670a7"
CATALOG_SHA="0113e016ca6c3264774e7d9bdb8d0f6fa67d4f7f833ebdeaad1e7ac13a49e18b"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n")


def build(source, binary, runtime):
    flags=["c++","-std=c++17","-O2","-I",str(source/"LR2/chart_radar"),
           "-I",str(source/"dep/sqlite")]
    if runtime:
        flags.append("-DV54_RUNTIME")
    cpp=HERE/"measure_clocks.cpp"
    dep=subprocess.check_output([*flags,"-MM",str(cpp)],text=True)
    paths=[Path(p).resolve() for p in shlex.split(dep.replace("\\\n"," ").split(":",1)[1])]
    before={str(p):sha(p.read_bytes()) for p in paths}
    binary.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run([*flags,str(cpp),"-l:libsqlite3.so.0","-o",str(binary)],check=True)
    if any(sha(p.read_bytes())!=before[str(p)] for p in paths):
        raise ValueError("A compile input changed while building")
    inputs={}
    for p in paths:
        key=("native/"+p.relative_to(source).as_posix()) if p.is_relative_to(source) else ("repository/"+p.relative_to(REPO).as_posix())
        inputs[key]=before[str(p)]
    return {"compiler":subprocess.check_output(["c++","--version"],text=True).splitlines()[0],
            "binary_sha256":sha(binary.read_bytes()),"inputs":dict(sorted(inputs.items()))}


def replay(binary, chunks, output, workers):
    def one(item):
        i,raw=item
        path=output/f"part-{i}.tsv"
        with path.open("wb") as stream:
            subprocess.run([str(binary)],input=raw,stdout=stream,check=True)
        return path.read_bytes()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        outputs=list(pool.map(one,enumerate(chunks)))
    parsed={}
    for raw in outputs:
        for row in csv.reader(io.StringIO(raw.decode()),delimiter="\t"):
            if len(row)!=5 or row[0] in parsed:
                raise ValueError("Invalid or duplicate native replay row")
            parsed[row[0]]=tuple(float(v) for v in row[1:])
    return parsed


def verified_baseline_cache(directory, source):
    info=json.loads((directory/"build.json").read_text())
    if sha((directory/"measure_clocks").read_bytes())!=info["binary_sha256"]:
        raise ValueError("Cached baseline executable changed")
    for name,expected in info["inputs"].items():
        prefix,relative=name.split("/",1)
        path=(source if prefix=="native" else REPO)/relative
        if sha(path.read_bytes())!=expected:
            raise ValueError("Cached baseline compile input changed: "+name)
    raw=(directory/"scores.json").read_bytes()
    check=json.loads((directory/"replay.json").read_text())
    if check["input_clocks_sha256"]!=CLOCK_SHA or check["scores_sha256"]!=sha(raw):
        raise ValueError("Cached baseline replay fingerprint differs")
    return info,json.loads(raw)


def main(args):
    private=args.private.resolve()
    if private.is_relative_to(REPO):
        raise ValueError("Original-clock intermediates must stay outside the repository")
    private.mkdir(parents=True,exist_ok=False)
    clocks=args.clocks.read_bytes()
    if sha(clocks)!=CLOCK_SHA:
        raise ValueError("Original onset input differs from the pinned source")
    lines=clocks.splitlines(keepends=True)
    if len(lines)!=2835:
        raise ValueError("Expected one complete input record per chart")
    chunks=[b"".join(lines[i::args.workers]) for i in range(args.workers)]
    baseline_raw=gzip.decompress((REPO/"v53/fingering/results/charts-v53s.tsv.gz").read_bytes())
    if sha(baseline_raw)!=CATALOG_SHA:
        raise ValueError("Archived S catalog changed")
    catalog=list(csv.reader(io.StringIO(baseline_raw.decode()),delimiter="\t"))
    if len(catalog)!=6238 or any(len(r)!=15 for r in catalog):
        raise ValueError("Unexpected catalog shape")
    build_info={}
    measured={}
    for name,source,runtime in (("S",args.baseline.resolve(),False),("v54",args.installed.resolve(),True)):
        if name=="S" and args.baseline_cache is not None:
            build_info[name],measured[name]=verified_baseline_cache(args.baseline_cache.resolve(),source)
            if len(measured[name])!=2835:
                raise ValueError("Incomplete cached baseline replay")
            continue
        where=private/name
        where.mkdir()
        binary=where/"measure_clocks"
        build_info[name]=build(source,binary,runtime)
        measured[name]=replay(binary,chunks,where,args.workers)
        if len(measured[name])!=2835:
            raise ValueError("Incomplete native clock replay")
    if set(measured["S"])!=set(measured["v54"]):
        raise ValueError("Baseline and runtime replay identifiers differ")
    mismatch=[]
    for row in catalog:
        old=measured["S"].get(row[0])
        if old is not None and (old[1]!=float(row[1]) or old[3]!=float(row[4])):
            mismatch.append({"md5":row[0],"source":row[-1],"notes":old[1]-float(row[1]),"jack":old[3]-float(row[4])})
    save(private/"baseline-mismatches.json",mismatch)
    if mismatch:
        raise ValueError("Pinned clock replay does not reproduce the S catalog; inspect private mismatch file")
    rows=[]
    changed={"NOTES":[],"JACK":[]}
    for row in catalog:
        if row[-1]!="timed":
            continue
        current=measured["v54"].get(row[0])
        if current is None:
            raise ValueError("A timed row lacks the original clock")
        new=row.copy()
        new[1]=f"{current[1]:.2f}"
        new[4]=f"{current[3]:.2f}"
        if any(new[j]!=row[j] for j in range(len(row)) if j not in (1,4)):
            raise AssertionError("An unchanged catalog field was modified")
        for axis,column in (("NOTES",1),("JACK",4)):
            changed[axis].append(float(new[column])-float(row[column]))
        rows.append(new)
    if len(rows)!=2640:
        raise ValueError("Unexpected timed export count")
    result="".join("\t".join(row)+"\n" for row in rows).encode()
    installer_spec=importlib.util.spec_from_file_location("catalog_v54_install",HERE/"install.py")
    installer=importlib.util.module_from_spec(installer_spec)
    installer_spec.loader.exec_module(installer)
    installed=json.loads((args.installed/installer.MANIFEST).read_text())
    if installed["cache_table"]!=installer.cache_table():
        raise ValueError("Runtime model changed since installation")
    installer.install(args.installed)
    args.output.mkdir(parents=True,exist_ok=True)
    table=args.output/"charts-v54.tsv.gz"
    table.write_bytes(gzip.compress(result,mtime=0))
    summary={"schema":"v54-original-clock-catalog-1","cache_table":installer.cache_table(),
             "input_clocks_sha256":CLOCK_SHA,"clock_charts":2835,"source_catalog_rows":6238,
             "baseline_reproduced_rows":2835,"baseline_reproduced_changed_axis_values":5670,
             "exported_timed_rows":len(rows),"excluded_summary_rows":3598,
             "excluded_clock_rows_marked_summary":195,
             "changed_axes_recomputed":["NOTES","JACK"],
             "unchanged_axes_lamps_traits_preserved_exactly":True,
             "table_sha256":sha(result),"compressed_sha256":sha(table.read_bytes()),
             "changes":{name:{"decreased":sum(x<-1e-8 for x in values),
                               "increased":sum(x>1e-8 for x in values),
                               "unchanged":sum(abs(x)<=1e-8 for x in values),
                               "minimum":min(values),"maximum":max(values)}
                        for name,values in changed.items()},
             "actual_fits":0,"new_human_validation":False,
             "build":build_info,
             "code_sha256":sha(Path(__file__).read_bytes())}
    save(args.output/"catalog-verification.json",summary)
    save(args.output/"catalog-manifest.json",{
        "schema":"v54-timed-catalog-1","version":"v54",
        "cache_table":installer.cache_table(),"catalog_file":"charts-v54.tsv",
        "rows":len(rows),"source_counts":{"timed":len(rows)},
        "gzip_sha256":sha(table.read_bytes()),"tsv_sha256":sha(result)})
    print(json.dumps({k:v for k,v in summary.items() if k!="build"},ensure_ascii=False,indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline",type=Path)
    parser.add_argument("installed",type=Path)
    parser.add_argument("clocks",type=Path)
    parser.add_argument("private",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--workers",type=int,default=3,choices=range(1,9))
    parser.add_argument("--baseline-cache",type=Path)
    main(parser.parse_args())
