"""4표 실물 중 CHORD가 0인 비중첩 화음을 동결된 두 네이티브 후보로 대조한다."""
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
TARGET="6a7a298ff1b6c61ffb1bb212a1e6509a"
NATIVE="0f3c512166e7b4f457c8b049a2d7ec3986282fdd907c17190ce03fa88494391d"
AXES=("notes","tech","delay","jack","chord","stamina","scratch","soflan")


def checksum(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def rng(rows,key):
    values=[float(r[key]) for r in rows]
    return [min(values),max(values)]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path);parser.add_argument("binary",type=Path)
    parser.add_argument("--check",action="store_true")
    a=parser.parse_args()
    if checksum(a.root/"native.tsv")!=NATIVE:raise ValueError("S 계산 입력이 동결본과 다름")
    titles={}; membership={}
    for table in ("satellite","stella","insane","overjoy"):
        for q in json.loads((a.root/"tables"/(table+".json")).read_bytes()):
            k=q["md5"].lower();titles.setdefault(k,q["title"]);membership.setdefault(k,[]).append(table)
    with (a.root/"native.tsv").open() as f:
        rows={r["md5"]:r for r in csv.DictReader(f,delimiter="\t") if r["md5"] in membership}
    if len(rows)!=6350 or len(membership)!=6350:raise ValueError("4표 MD5 합집합 불일치")
    cells={}
    for k,r in rows.items():
        dis=int(float(r["motion_disjoint_chord_transitions"]))
        band="none" if dis==0 else "1_9" if dis<10 else "10_99" if dis<100 else "100_plus"
        state="zero" if float(r["axis_chord"])==0. else "positive"
        cells.setdefault((state,band),[]).append(k)
    same=[k for (s,b),ks in cells.items() if s=="zero" and b!="none" for k in ks]
    chosen={TARGET:"target"}
    if len(same)<=12:
        chosen.update({k:"all_other_zero_disjoint" for k in sorted(same) if k!=TARGET})
    else:
        for b in ("1_9","10_99","100_plus"):
            if group:=cells.get(("zero",b)):
                winner=min(group,key=lambda k:(-float(rows[k]["motion_disjoint_chord_transitions"])/float(rows[k]["motion_heads"]),k))
                chosen.setdefault(winner,b)
    def distance(k):
        return sum(math.log(float(rows[k][name])/float(rows[TARGET][name]))**2 for name in ("motion_heads","motion_duration")),k
    for state,band in (("zero","none"),("positive","100_plus"),("positive","none")):
        pool=cells.get((state,band),[])
        if pool:chosen[min(pool,key=distance)]=state+"_"+band
    role=HERE.parent/"axisroles/result.json";grip=HERE.parent/"chordstudy/result.json"
    r=json.loads(role.read_bytes())["frozen"];g=json.loads(grip.read_bytes())
    params=r["choice"]["p"]
    paths=[a.root/"charts"/(k+".bms") for k in chosen]
    for k,p in zip(chosen,paths):
        if hashlib.md5(p.read_bytes()).hexdigest()!=k:raise ValueError("선정 원본 MD5 불일치")
    cmd=[a.binary,*map(str,[params["moment"],params["power"],*g["full_prices"],*r["prices"]]),*paths]
    run=subprocess.run(cmd,capture_output=True,text=True,check=True)
    private=a.root/"chordcheck";private.mkdir(exist_ok=True,mode=0o700)
    (private/"conditions.tsv").write_text(run.stdout)
    observations=list(csv.DictReader(io.StringIO(run.stdout),delimiter="\t"))
    charts=[]
    for k,why in chosen.items():
        data=[z for z in observations if z["md5"]==k]
        parts={}
        for name in ("full","longest","fixed_control"):
            group=[z for z in data if z["part"]==name]
            if not group:continue
            meta={};at_speed={}
            for speed in sorted({float(z["speed"]) for z in group}):
                got=[z for z in group if float(z["speed"])==speed]
                average,=[z for z in got if z["order"]=="aggregate"]
                physical=[z for z in got if z["order"]!="aggregate"]
                if len(physical)!=12:raise ValueError("여섯 배치·두 장비 누락")
                meta={j:int(average[j]) for j in ("key_rows","chord_rows","disjoint","fixed_repeats","pivot_changes")}
                meta.update(first=float(average["first"]),last=float(average["last"]))
                fields=("s_jack","s_chord","grip_chord","role_jack","role_chord")
                at_speed[str(speed)]=dict(aggregate={j:float(average[j]) for j in fields},
                    devices={d:{j:rng([z for z in physical if z["device"]==d],j) for j in fields} for d in ("keyboard","controller")})
            parts[name]=dict(**meta,by_speed=at_speed)
        one=parts["full"];rate=one["by_speed"]["1.0"]["aggregate"]
        if (math.floor(rate["s_chord"]*100+.5)/100!=float(rows[k]["axis_chord"]) or
                math.floor(rate["s_jack"]*100+.5)/100!=float(rows[k]["axis_jack"]) or
                one["disjoint"]!=int(float(rows[k]["motion_disjoint_chord_transitions"]))):
            raise ValueError("S 원속 원본/네이티브 카탈로그 불일치: "+k)
        if float(rows[k]["axis_chord"])==0 and rate["s_chord"]!=0.:
            raise ValueError("표시 반올림 때문에 0으로 보이는 차분: "+k)
        for group in (parts.get("longest"),parts.get("fixed_control")):
            if group and group["key_rows"]!=parts["longest"]["key_rows"]:raise ValueError("합성 time control 불일치")
        if "fixed_control" in parts and (parts["fixed_control"]["disjoint"]!=0 or
                parts["longest"]["disjoint"]!=parts["longest"]["key_rows"]-1):
            raise ValueError("실물 구절 / 합성 대조 전환 누락")
        base={ax:float(rows[k]["axis_"+ax]) for ax in AXES}
        peaks={label:max(z,key=z.get) for label,z in [("S",base),("grip",dict(base,chord=rate["grip_chord"])),
                                                    ("axisroles",dict(base,chord=rate["role_chord"],jack=rate["role_jack"]))]}
        charts.append(dict(why=why,title=titles[k],tables=membership[k],original_axes=base,computed_peaks=peaks,parts=parts))
    hist={state:{b:len(cells.get((state,b),[])) for b in ("none","1_9","10_99","100_plus")} for state in ("zero","positive")}
    result=dict(unique_table_charts=len(rows),candidate_fits=0,unit="unrounded points",catalog_counts=hist,cases=charts,
                native_sha256=NATIVE,price_inputs={"axisroles":checksum(role),"chordstudy":checksum(grip)})
    payload=(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)+"\n").encode()
    if a.check:
        if (HERE/"results/chordcheck.json").read_bytes()!=payload:raise ValueError("재검산 결과 불일치")
        print("4표 동결 후보의 네이티브 실물 검산 일치")
    else:print(payload.decode(),end="")


if __name__=="__main__":main()
