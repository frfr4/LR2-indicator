"""원본 경로 명세만 읽어 동결 계수의 외부 8축을 C++로 재생하고 Python 식과 대조한다."""
from concurrent.futures import ThreadPoolExecutor
import csv
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import argparse
import hashlib
from extract import digest, FIELDS

AXES="NOTES TECH DELAY JACK CHORD STAMINA SCRATCH SOF-LAN".split()
NAMES=["s_delay",*FIELDS[:21]]
def main(a):
    os.umask(0o077)
    freeze=json.loads((a.out/"frozen.json").read_bytes())
    if freeze["predictions_sha256"]!=digest(a.out/"predictions.tsv"):raise ValueError("동결표 변경")
    with a.physical.open() as f:
        reader=csv.DictReader(f,delimiter="\t")
        if reader.fieldnames!=["md5","bms"]:raise ValueError("원본 경로만 허용")
        rows=sorted((r["md5"],Path(r["bms"])) for r in reader)
    if len(rows)!=len(dict(rows)):raise ValueError("중복 입력")
    inputs={}
    for md,path in rows:
        data=path.read_bytes()
        if hashlib.md5(data).hexdigest()!=md or path.stem!=md:raise ValueError("원본 변경")
        inputs[md]=hashlib.sha256(data).hexdigest()
    b=[freeze["weights"][k] for k in NAMES]
    prices=a.out/"prices.txt"
    if list(map(float,prices.read_text().split()))!=b:raise ValueError("동결 계수와 불일치")
    provenance=dict(physical=digest(a.physical),exe=digest(a.exe),freeze=digest(a.out/"frozen.json"),
                      bms_list_sha256=hashlib.sha256(json.dumps(inputs,sort_keys=True).encode()).hexdigest())
    version=hashlib.sha256(json.dumps(provenance,sort_keys=True).encode()).hexdigest()
    def run(part):
        x=subprocess.run([a.exe,prices,"native-all"],input="".join(str(p)+"\n" for _,p in part),
                         capture_output=True,text=True,check=True).stdout.splitlines()
        if [r.split()[0] for r in x]!=[m for m,_ in part]:raise ValueError("외부 출력 MD5 불일치")
        return [(r.split()[0],r) for r in x]
    with sqlite3.connect(a.out/("external-"+version+".sqlite")) as db:
        db.execute("create table if not exists pred(md text primary key, line text not null)")
        seen={r for r, in db.execute("select md from pred")}
        todo=[r for r in rows if r[0] not in seen]
        batches=[todo[i:i+8] for i in range(0,len(todo),8)]
        with ThreadPoolExecutor(max_workers=a.jobs) as pool:
            for part in pool.map(run,batches):
                with db:db.executemany("insert into pred values(?,?)",part)
        result=list(db.execute("select line from pred order by md"))
    if len(result)!=len(rows):raise ValueError("외부 예측 누락")
    maxerr=0.
    pred=a.out/"external-predictions.tsv";base=a.out/"external-s.tsv"
    with pred.open("w") as f,base.open("w") as ref:
        header="\t".join(["md5",*AXES])+"\n"
        f.write(header);ref.write(header)
        for line, in result:
            md,*val=line.split()
            s=list(map(float,val[:8]));x=list(map(float,val[8:-1]));native=float(val[-1])
            recalculated=sum(v*w for v,w in zip(x,b,strict=True))
            maxerr=max(maxerr,abs(recalculated-native))
            fmt=lambda a: md+"\t"+"\t".join(format(v,".17g") for v in a)+"\n"
            ref.write(fmt(s))
            s[2]=native;f.write(fmt(s))
    if maxerr>1e-9:raise ValueError("외부 실물 C++ 동치 오류")
    (a.out/"external.json").write_text(json.dumps(dict(**provenance,inputs=len(rows),max_cpp_delta=maxerr,
        predicted_sha256=digest(pred),baseline_sha256=digest(base),external_labels_read=0),indent=2)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("physical","out","exe"):p.add_argument(k,type=Path)
    p.add_argument("--jobs",type=int,choices=(1,2),default=1)
    main(p.parse_args())
