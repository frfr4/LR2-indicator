"""실제 BMS 디코더에서 그립 정렬, 정속, BPM/스크롤 상쇄, STOP 및 TOTAL 분리를 확인한다."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile

COLUMNS=["aligned_easy","aligned_hard","mean_easy","mean_hard"]

def chart(kind,heavy,total=300):
    masks=[1 if i%2==0 else 8 for i in range(48)]
    masks[heavy]=127
    lines=["#PLAYER 1","#TITLE synthetic","#BPM 120","#TOTAL "+str(total),"#SCROLL01 2",
           "#SCROLL02 0.5","#SCROLL03 -1","#BPM01 240","#STOP01 48"]
    lines+=dict(steady=[],change=["#001SC:01"],cancel=["#00108:01","#001SC:02"],
                stop=["#00109:01"],reverse=["#001SC:03"])[kind]
    for bar in range(3):
        for lane,channel in enumerate(["11","12","13","14","15","18","19"]):
            cells="".join("01" if mask & (1<<lane) else "00" for mask in masks[16*bar:16*(bar+1)])
            if "01" in cells:lines.append(f"#{bar:03d}{channel}:{cells}")
    return ("\n".join(lines)+"\n").encode()

def run(exe):
    cases={"steady":("steady",17,300),"at_change":("change",17,300),"elsewhere":("change",23,300),
           "total":("change",17,900),"compensated":("cancel",17,300),"stop":("stop",17,300),
           "reverse":("reverse",17,300)}
    with tempfile.TemporaryDirectory() as tmp:
        paths=[]
        for kind,heavy,total in cases.values():
            raw=chart(kind,heavy,total)
            p=Path(tmp)/(hashlib.md5(raw).hexdigest()+".bms");p.write_bytes(raw);paths.append(p)
        out=subprocess.check_output([exe],input="".join(str(p)+"\n" for p in paths),text=True)
    records=list(csv.DictReader(io.StringIO(out),delimiter="\t"))
    assert len(records)==len(cases)
    values={k:[float(row[f]) for f in COLUMNS] for k,row in zip(cases,records,strict=True)}
    assert values["steady"]==values["compensated"]==[0.]*4
    assert values["at_change"]==values["total"]
    assert all(values["at_change"][i]>values["elsewhere"][i] for i in (0,1))
    assert abs(values["at_change"][3]-values["elsewhere"][3])<1e-12
    assert all(v>0 for key in ("reverse","stop") for v in values[key])
    return {"order":COLUMNS,"cases":values}

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("exe",type=Path)
    print(json.dumps(run(ap.parse_args().exe.resolve()),ensure_ascii=False,indent=2))
