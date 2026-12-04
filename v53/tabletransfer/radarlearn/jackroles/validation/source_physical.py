"""소스 교체 후보의 고정 468쌍과 79조건을 개발 담당과 다른 실행기로 계산한다."""
import argparse
import csv
import io
import json
from pathlib import Path
import subprocess

import numpy as np

from clocks import paths_for, sha, table


def check(private):
    p=private/"jackroles-20261204"
    work=p/"validation"
    frozen=json.loads((p/"source/frozen.json").read_bytes())
    files,_,_,synth,legacy,patterns,bpms=paths_for(private)
    ids=sorted(synth|set(legacy.values()))
    packet="".join(str(files[k])+"\n" for k in ids)
    cmd=[str(work/"source/legacy"),str(frozen["native_reference_cost_per_hz"]["JACK"])]
    six=subprocess.check_output(cmd,input=packet,text=True)
    score={x[0]:np.array(list(map(float,x[1:]))) for x in csv.reader(io.StringIO(six),delimiter="\t")}
    assert sorted(score)==ids and all(v.shape==(6,) and np.isfinite(v).all() for v in score.values())
    steps=[]
    for pat in patterns:
        ordered=np.stack([score[legacy[pat,bpm]] for bpm in bpms])
        steps.extend(np.diff(ordered,axis=0).reshape(-1))
    assert len(steps)==468
    data=subprocess.check_output([p/"source/measure"],input=packet,text=True)
    direct={r["md5"]:r for r in csv.DictReader(io.StringIO(data),delimiter="\t")}
    assert set(direct)==set(ids)
    recheck=max(abs(vals[0]-float(direct[k]["jack"])) for k,vals in score.items())
    assert recheck<1e-8
    cases=json.loads((work/"cases.json").read_bytes())
    s={r["case"]:r for r in table(work/"v2/synthetic.tsv")}
    out=[]
    for row in cases:
        k=row["md5"]
        data=direct[k]
        base=s[row["case"]]
        out.append(dict(case=row["case"],TECH=float(base["s_TECH"])+float(data["short_cost"]),
                        CHORD=float(data["chord"]),JACK=float(data["jack"])))
    target=work/"source/synthetic.tsv"
    with target.open("w",newline="") as f:
        writer=csv.DictWriter(f,list(out[0]),delimiter="\t",lineterminator="\n")
        writer.writeheader();writer.writerows(out)
    report=dict(pairs=len(steps),decreases=int(np.sum(np.array(steps)<0)),ties=int(np.sum(np.array(steps)==0)),
                minimum=float(min(steps)),direct_replay_max=recheck,synthetic_conditions=len(out),
                synthetic_sha256=sha(target))
    (work/"source/legacy.json").write_text(json.dumps(report,indent=2)+"\n")
    print(report)


if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("private",type=Path)
    check(a.parse_args().private.resolve())
