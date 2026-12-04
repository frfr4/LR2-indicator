"""원시 S 예측을 합성 대조 파일마다 실제로 재생해 기존 게이지 동작을 검사한다."""
import argparse
import csv
import io
import json
from pathlib import Path
import subprocess


def run(work,probe):
    cases=json.loads((work/"cases.json").read_bytes())
    keys=sorted({r["md5"] for r in cases})
    packet="".join(str(work/"charts"/(k+".bms"))+"\n" for k in keys)
    data=subprocess.check_output([probe],input=packet,text=True)
    bykey={r["md5"]:r for r in csv.DictReader(io.StringIO(data),delimiter="\t")}
    assert set(bykey)==set(keys)
    (work/"synthetic-native.tsv").write_text(data)
    hard_equal, hard_pairs, easy_defined, easy_pairs = 0,0,0,0
    for rank in (0,2,3):
        selected=sorted((r for r in cases if r["case"].startswith("gauge-") and r["rank"]==rank),
                        key=lambda x:x["total"])
        for row in selected:
            v=bykey[row["md5"]]
            assert int(float(v["gauge_total"]))==row["total"] and int(float(v["gauge_rank"]))==rank
        for a,b in zip(selected,selected[1:]):
            u,v=bykey[a["md5"]],bykey[b["md5"]]
            if u["gauge_poor"]==v["gauge_poor"]:
                hard_pairs+=1
                hard_equal+=float(u["s_hard"])==float(v["s_hard"])
            if u["gauge_easy_available"]==v["gauge_easy_available"]=="1":
                easy_pairs+=1
                easy_defined+=float(v["s_easy"])<=float(u["s_easy"])+1e-9
    result=dict(native_charts=len(bykey),gauge_conditions=30,
                equal_poor_adjacent_pairs=hard_pairs,equal_hard=hard_equal,
                available_easy_adjacent_pairs=easy_pairs,nonincreasing_easy=easy_defined)
    (work/"gauge.json").write_text(json.dumps(result,indent=2)+"\n")
    print(result)


if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("work",type=Path)
    a.add_argument("probe",type=Path)
    args=a.parse_args()
    run(args.work.resolve(),args.probe.resolve())
