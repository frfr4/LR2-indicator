"""동결한 C++ 계산을 MD5/원본 SHA로 재개하고 기준 S의 나머지 축과 연결한다."""
import argparse
import concurrent.futures
import csv
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
AXES = ("NOTES", "TECH", "DELAY", "JACK", "CHORD", "STAMINA", "SCRATCH", "SOF-LAN")


def read(path):
    with path.open() as file:
        return list(csv.DictReader(file, delimiter="\t"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("private", type=Path)
    p.add_argument("part", choices=["home", "other", "controls", "check"])
    p.add_argument("--workers", type=int, default=3)
    args = p.parse_args()
    private = args.private.resolve()
    study = private/"jackroles-20261204"
    out = study/"local"
    exe = out/"score"
    natives = [private/"tabletransfer/native.tsv",private/"radarlearn-20261204/data/external/native.tsv"]
    original = {r["md5"]:r for file in natives for r in read(file)}
    raw = {r["md5"]:r for r in read(study/"baseline/raw-s.tsv")}
    assert len(original)==len(raw)==7188 and original.keys()==raw.keys()
    paths = {f.stem:f for folder in ("tabletransfer/charts","identifiability-sources/charts","identifiability-sources/external")
             for f in (private/folder).glob("*.bms")}
    external=private/"radarlearn-20261204/data/external"
    paths.update({r["md5"]:external/r["bms"] for r in read(external/"physical-relative.tsv")})
    keys = sorted(original)
    priority=[]
    if args.part=="other":
        for file in natives:
            ordered=sorted(read(file),key=lambda r:(float(r["axis_jack"]),r["md5"]))
            for q in range(4):
                quarter=ordered[q*len(ordered)//4:(q+1)*len(ordered)//4]
                priority.extend(r["md5"] for r in sorted(quarter,key=lambda r:hashlib.sha256(
                    ("local-six-order|"+r["md5"]).encode()).digest())[:16])
        assert len(set(priority))==128
        sampled=set(priority)
        exceptions=out/"clock-exceptions.txt"
        second=exceptions.read_text().splitlines() if exceptions.is_file() else []
        if not set(second)<=set(keys):raise ValueError("정규화 시계 예외 목록이 다릅니다")
        special=set(second)
        keys=priority+[k for k in second if k not in sampled]+[k for k in keys if k not in sampled and k not in special]
    if args.part=="controls":
        paths = {f.stem:f for folder in (study/"validation/charts",study/"baseline/controls") for f in folder.glob("*.bms")}
        keys = sorted(paths)
    if args.part=="check":
        keys = sorted(keys,key=lambda k:hashlib.sha256(("native-local|"+k).encode()).digest())[:12]
    mode = "six" if args.part=="controls" else args.part
    frozen = {"method":"local-source-only", "training_fits":0, "candidate_count":1,
              "protocol_sha256":digest(HERE/"protocol.md"),"rule_sha256":digest(HERE/"handoff.hpp"),
              "source_sha256":digest(out/"headers/contact.hpp"),"runner_sha256":digest(exe),
              "native_sha256":[digest(f) for f in natives],"raw_s_sha256":digest(study/"baseline/raw-s.tsv")}
    identity = json.dumps(frozen,indent=2)+"\n"
    freeze = out/"frozen.json"
    if not freeze.exists():
        with tempfile.NamedTemporaryFile("w",dir=out,delete=False) as tmp:
            tmp.write(identity)
        try:
            os.link(tmp.name,freeze)
        except FileExistsError:
            pass
        finally:
            os.unlink(tmp.name)
    if freeze.read_text()!=identity:raise ValueError("다른 입력·소스의 체크포인트입니다")
    with sqlite3.connect(out/(args.part+".sqlite")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS results(md TEXT PRIMARY KEY, sha TEXT, vals TEXT)")
        known = dict(db.execute("SELECT md,sha FROM results"))
        if not set(known)<=set(keys):raise ValueError("이전 표본 범위 불일치")
        content = {}
        for k in keys:
            data=paths[k].read_bytes()
            if hashlib.md5(data).hexdigest()!=k:raise ValueError("원본 MD5 불일치")
            sha=hashlib.sha256(data).hexdigest()
            if k in known and known[k]!=sha:raise ValueError("이전 입력 SHA 불일치")
            content[k]=sha
        remaining=[k for k in keys if k not in known]
        def block(subset):
            lines="".join(k+"\t"+str(paths[k])+"\n" for k in subset)
            output=subprocess.run([str(exe),mode],input=lines,text=True,capture_output=True)
            if output.returncode:raise RuntimeError(output.stderr)
            rows=[line.split("\t") for line in output.stdout.splitlines()]
            if [r[0] for r in rows]!=subset:raise ValueError("계산 누락")
            return [(r[0],content[r[0]],"\t".join(r[1:])) for r in rows]
        batches=[remaining[i:i+6] for i in range(0,len(remaining),6)]
        with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
            for data in pool.map(block,batches):
                db.executemany("INSERT INTO results VALUES(?,?,?)",data);db.commit()
                if priority and not (out/"other128.json").is_file():
                    subset=set(priority)
                    records={k:list(map(float,v.split("\t"))) for k,v in db.execute("SELECT md,vals FROM results") if k in subset}
                    if len(records)==128:
                        differences=[z for v in records.values() for i in range(0,len(v),3)
                                     for z in (v[i+1]-v[i],v[i+2]-v[i+1])]
                        snapshot={"charts":128,"additional_layouts":5,"pairs":len(differences),
                                  "reversals":sum(z<0 for z in differences),"minimum":min(differences)}
                        (out/"other128.json").write_text(json.dumps(snapshot,indent=2)+"\n")
        values={k:list(map(float,v.split("\t"))) for k,v in db.execute("SELECT md,vals FROM results")}
    if set(values)!=set(keys):raise ValueError("측정 누락")
    inversions=0; pairs=0; minimum=None
    for seq in values.values():
        for i in range(0,len(seq),3):
            a,b,c=seq[i:i+3]
            for delta in (b-a,c-b):
                pairs+=1; inversions+=int(delta<0);minimum=delta if minimum is None else min(delta,minimum)
    report={"charts":len(keys),"pairs":pairs,"raw_speed_reversals":inversions,"smallest_delta":minimum}
    if args.part=="home":
        with tempfile.NamedTemporaryFile("w",dir=out,delete=False,newline="") as file:
            w=csv.writer(file,delimiter="\t",lineterminator="\n")
            w.writerow(("md5",*AXES))
            for k in keys:
                row=original[k]
                prior=[float(row["axis_"+a.lower().replace("-","")]) for a in AXES]
                prior[1]=float(raw[k]["tech_raw"]);prior[3]=values[k][1];prior[4]=float(raw[k]["chord_raw"])
                w.writerow((k,*prior))
        os.replace(file.name,out/"predictions.tsv")
        report["prediction_sha256"]=digest(out/"predictions.tsv")
    (out/(args.part+".json")).write_text(json.dumps(report,indent=2)+"\n")
    print(report,flush=True)

if __name__=="__main__":
    main()
