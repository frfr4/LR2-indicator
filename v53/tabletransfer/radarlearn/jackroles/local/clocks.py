"""현재 장비의 C++ double에서 순수 가속 때 S의 정규화 형상이 동일한 곡 수를 센다."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    args=p.parse_args()
    root=args.private.resolve()
    out=root/"jackroles-20261204/local"
    actual={}
    for folder in ("tabletransfer/charts","identifiability-sources/charts","identifiability-sources/external"):
        actual.update({p.stem:p for p in (root/folder).glob("*.bms")})
    external=root/"radarlearn-20261204/data/external"
    with (external/"physical-relative.tsv").open() as f:
        actual.update({r["md5"]:external/r["bms"] for r in csv.DictReader(f,delimiter="\t")})
    with (out/"predictions.tsv").open() as f:
        keys=sorted(r["md5"] for r in csv.DictReader(f,delimiter="\t"))
    with tempfile.TemporaryDirectory() as folder:
        exe=Path(folder)/"clocks"
        subprocess.run(["c++","-O2","-std=c++17","-I"+str(out/"headers"),str(HERE/"clock_check.cpp"),
                        "-o",str(exe)],check=True)
        packet="".join(k+"\t"+str(actual[k])+"\n" for k in keys)
        values=subprocess.check_output([exe],input=packet,text=True).splitlines()
    rows=[x.split("\t") for x in values]
    if [r[0] for r in rows]!=keys:raise ValueError("비교 누락")
    unchanged=sum(int(a)==0 for r in rows for a in (r[1],r[3]))
    shared_ticks=sum(int(a)==0 for r in rows for a in (r[2],r[4]))
    exceptions=[r[0] for r in rows if int(r[2]) or int(r[4])]
    (out/"clock-exceptions.txt").write_text("".join(k+"\n" for k in exceptions))
    report={"charts":len(keys),"two_adjacent_rates":len(keys)*2,"both_adjacent_shape_exact":sum(r[1]==r[3]=="0" for r in rows),
            "shape_exact_pairs":unchanged,"shape_differs_pairs":len(keys)*2-unchanged,
            "all_six_layouts_shape_exact_pairs":6*unchanged,"common_knot_ticks_identical_pairs":shared_ticks,
            "common_knot_ticks_differ_pairs":len(keys)*2-shared_ticks,"affected_charts":len(exceptions)}
    (out/"clock-check.json").write_text(json.dumps(report,indent=2)+"\n")
    print(report)


if __name__=="__main__":
    main()
