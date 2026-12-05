"""Generate only J/C/T columns from exact BMS terms and exported runtime code.

All other existing catalogue fields are preserved verbatim. Differences
already present between the old catalogue and exact-BMS v54 are reported
separately, including lamps. No labels, private corpus lists, or network are
used. Individual native measurements remain in the caller's private directory.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import statistics
import subprocess

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
AXES=("NOTES","TECH","DELAY","JACK","CHORD","STAMINA","SCRATCH","SOF-LAN")
TARGETS=(("JACK",4),("CHORD",5),("TECH",2))
RUNTIME=(REPO/"v57/runtime/return_balance_v57.hpp",REPO/"v57/runtime/return_balance_weights_v57.hpp")

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,sort_keys=True,indent=2,allow_nan=False)+"\n")

def module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result)
    return result

def build(native,private):
    where=private/"catalogue-build";where.mkdir(parents=True,exist_ok=True)
    binary=where/"catalogue-replay";manifest=where/"build.json"
    if manifest.exists():
        saved=json.loads(manifest.read_text())
        if sha(binary)==saved["binary_sha256"] and all(sha(Path(p))==h for p,h in saved["dependencies"].items()):
            return binary,saved
        raise ValueError("Preserve the existing build; source changed after replay build")
    dep=where/"dependencies.d"
    command=["c++","-std=c++17","-O2","-MMD","-MF",str(dep),"-I",str(native/"LR2/chart_radar"),str(HERE/"catalogue_replay.cpp"),"-o",str(binary)]
    result=subprocess.run(command,capture_output=True,text=True)
    if result.returncode:raise RuntimeError(result.stderr)
    dependencies=shlex.split(dep.read_text().replace("\\\n"," ").split(":",1)[1])
    saved={"compiler":subprocess.check_output(["c++","--version"],text=True).splitlines()[0],
           "command":command,"binary_sha256":sha(binary),"dependencies":{str(Path(p).resolve()):sha(p) for p in dependencies}}
    write(manifest,saved)
    return binary,saved

def records(path):
    data=[json.loads(line) for line in gzip.decompress(path.read_bytes()).splitlines() if line]
    result={row["id"]:row for row in data}
    if len(result)!=len(data):raise ValueError("Duplicate exact-native chart")
    return result

def distribution(values):
    return {"count":len(values),"decreased":sum(x<0. for x in values),"increased":sum(x>0. for x in values),
            "unchanged":sum(x==0. for x in values),"mean":statistics.fmean(values),"minimum":min(values),"maximum":max(values)}

def main(args):
    private=args.private.resolve();native=args.native.resolve();output=args.output.resolve()
    if private.is_relative_to(REPO):raise ValueError("Native evidence must remain private")
    binary,build_info=build(native,private)
    if args.build_only:
        print(json.dumps({"replay_binary_sha256":build_info["binary_sha256"],"built":True}));return
    validation_path=HERE/"source-native-catalogue.json"
    if not validation_path.is_file():raise ValueError("Full 2640-original native validation is not complete; no catalogue may be generated")
    validation=json.loads(validation_path.read_text())
    if validation["completed_originals"]!=2640 or validation["failed_originals"]!=0 or not validation["all_native_preservation_passed"]:
        raise ValueError("Complete, unchanged exact-native preservation is required")
    source=module(REPO/"v57/integration/restore_public_catalog.py","public_catalogue")
    ids,provenance=source.public_ids()
    baseline_file=private/"actual-native-baseline.jsonl.gz";candidate_file=private/"actual-native-candidate.jsonl.gz"
    for name,path in (("baseline",baseline_file),("candidate",candidate_file)):
        if sha(path)!=validation["private_output_sha256"][name]:raise ValueError("Native output changed after validation")
    baseline,candidate=records(baseline_file),records(candidate_file)
    if set(baseline)!=set(ids) or set(candidate)!=set(ids):raise ValueError("Public catalogue identity set changed")
    prior_raw=gzip.decompress(source.SOURCE.read_bytes())
    old_rows=[line.split("\t") for line in prior_raw.decode().splitlines()]
    if len(old_rows)!=2640 or any(len(r)!=15 or r[-1]!="timed" for r in old_rows):raise ValueError("Unexpected public catalogue schema")
    if [r[0] for r in old_rows]!=ids:raise ValueError("Public catalogue order changed")
    payload="".join(md+"\t"+"\t".join(format(x,".17g") for x in candidate[md]["features8"])+"\n" for md in ids)
    replay=subprocess.run([str(binary)],input=payload,text=True,capture_output=True,check=True,timeout=180)
    parsed=[row.split("\t") for row in replay.stdout.splitlines()]
    if len(parsed)!=2640 or [r[0] for r in parsed]!=ids or any(len(r)!=7 for r in parsed):raise ValueError("Incomplete runtime feature replay")
    values={r[0]:{"raw":list(map(float,r[1:4])),"display":list(map(float,r[4:7]))} for r in parsed}
    (private/"catalogue-runtime-replay.tsv").write_text(replay.stdout)
    drift={axis:[] for axis in AXES}
    drift.update({name:[] for name in ("late","recovery_shortfall","poor_cents","HARD","EASY")})
    changed={axis:[] for axis,_ in TARGETS};prior_changed={axis:[] for axis,_ in TARGETS}
    details=[];new_rows=[]
    for old in old_rows:
        md=old[0];base=baseline[md];current=candidate[md];new=old.copy();difference={}
        original_fields=dict(zip(AXES,base["score8"]))
        original_fields.update(late=base["late"],recovery_shortfall=base["recovery_shortfall"],poor_cents=base["poor_cents"],HARD=base["lamps"][1],EASY=base["lamps"][0])
        for j,(name,value) in enumerate(original_fields.items(),1):
            delta=value-float(old[j]);drift[name].append(delta)
            if delta!=0.:difference[name]=delta
        if difference:details.append({"id":md,"existing_catalogue_to_exact_BMS_v54":difference})
        for k,(axis,column) in enumerate(TARGETS):
            value=values[md]["display"][k];new[column]=f"{value:.2f}"
            changed[axis].append(value-float(old[column]));prior_changed[axis].append(value-current["score8"][column-1])
        if any(new[j]!=old[j] for j in range(15) if j not in (2,4,5)):raise ValueError("An unrequested catalogue field changed")
        new_rows.append(new)
    write(private/"catalogue-existing-native-differences.json",details)
    packed="".join("\t".join(row)+"\n" for row in new_rows).encode()
    output.mkdir(parents=True,exist_ok=False)
    table=output/"charts-v57.tsv.gz";table.write_bytes(gzip.compress(packed,mtime=0))
    installer=module(REPO/"v57/install.py","v57_catalogue_install")
    cache_table=installer.cache_table()
    inputs={"public_catalogue":sha(source.SOURCE),"exact_BMS_baseline":sha(baseline_file),"exact_BMS_corrected_source":sha(candidate_file),
            "source_validation":sha(validation_path),"runtime_replay":sha(private/"catalogue-runtime-replay.tsv")}
    public_build={"compiler":build_info["compiler"],"binary_sha256":build_info["binary_sha256"],
                  "runtime_source_sha256":{p.relative_to(REPO).as_posix():sha(p) for p in RUNTIME},"replay_source_sha256":sha(HERE/"catalogue_replay.cpp")}
    result={"schema":"v57-exact-BMS-three-axis-catalogue-1","rows":len(new_rows),"cache_table":cache_table,"public_source":provenance,"input_sha256":inputs,
            "changed_columns":[axis for axis,_ in TARGETS],"unchanged_catalogue_columns_preserved_as_strings":True,
            "target_values":"exported C++ product raw(Terms) and round(100*x)/100 on exact original BMS source8",
            "whole_public_cohort_redecoded":True,"new_target_against_existing_catalogue":{k:distribution(v) for k,v in changed.items()},
            "new_target_against_corrected_source_original_prices":{k:distribution(v) for k,v in prior_changed.items()},
            "existing_catalogue_to_exact_BMS_v54":{k:distribution(v) for k,v in drift.items()},
            "existing_difference_policy":"preserve all old non-target catalogue fields; report pre-existing live-native differences separately",
            "private_existing_difference_sha256":sha(private/"catalogue-existing-native-differences.json"),
            "table_sha256":hashlib.sha256(packed).hexdigest(),"compressed_sha256":sha(table),"runtime_build":public_build,
            "code_sha256":sha(Path(__file__)),"installer_sha256":sha(REPO/"v57/install.py"),"actual_fits":0,"new_labels_opened":0,"outside808_truth_opened":False,"network_requests":0,"Windows_builds":0}
    write(output/"catalogue-verification.json",result)
    write(output/"catalogue-manifest.json",{"schema":"v57-timed-catalogue-1","version":"v57","catalog_file":"charts-v57.tsv","cache_table":cache_table,"rows":2640,
          "source_counts":{"timed":2640},"gzip_sha256":sha(table),"tsv_sha256":hashlib.sha256(packed).hexdigest(),
          "target_axes_from_exact_original_BMS":True,"non_target_columns_preserved_exactly":True,"verification_sha256":sha(output/"catalogue-verification.json")})
    print(json.dumps({"complete_rows":2640,"changed_target_axes":{k:distribution(v) for k,v in changed.items()},
          "preexisting_difference_counts":{k:sum(vv!=0. for vv in v) for k,v in drift.items()},"table_sha256":result["table_sha256"]},sort_keys=True))

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("native",type=Path);parser.add_argument("private",type=Path);parser.add_argument("output",type=Path)
    parser.add_argument("--build-only",action="store_true");main(parser.parse_args())
