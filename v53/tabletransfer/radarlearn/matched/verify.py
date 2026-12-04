"""짝의 비공개 시각에서 원본을 다시 디코드해 누름·유지·손가락 교체·경계 해시를 검산한다."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import os
import statistics
import subprocess
from collect import boundary,digest

def check(private,out,exe):
    os.umask(0o077)
    allow,border=boundary(private/"radarlearn-20261204/data")
    summary=json.loads((out/"summary.json").read_bytes());assert border==summary["source"]["version"]["boundary"]
    pairs=[json.loads(row) for row in (out/"pairs.jsonl").read_text().splitlines()]
    sections=[v[k] for v in pairs for k in ("left","right")]
    assert len({s["expanded_family"] for s in sections})==len(sections)
    assert len({s["pair_id"] for s in pairs})==len(pairs)
    external_dir=private/"radarlearn-20261204/data/external"
    roots={s["expanded_family"] for s in sections}
    with (external_dir/"old-crosswalk.tsv").open() as f:
        protected={r["family"] for r in csv.DictReader(f,delimiter="\t") if r["old_role"]!="train"}
    with (external_dir/"charts.tsv").open() as f:
        external={r["family"] for r in csv.DictReader(f,delimiter="\t")}
    assert not (roots & protected or roots & external)
    files=[private/f for f in ("tabletransfer/charts","identifiability-sources/charts","identifiability-sources/external")]
    lines=[];ids=set()
    for s in sections:
        md=s["chart"]
        assert md not in ids and allow[md]["family"]==s["expanded_family"]
        ids.add(md)
        p=next(folder/(md+".bms") for folder in files if (folder/(md+".bms")).is_file())
        assert hashlib.md5(p.read_bytes()).hexdigest()==md
        lines.append(f"{p}\t{s['start']:.17g}\t{s['end']:.17g}\n")
    output=subprocess.run([exe],input="".join(lines),capture_output=True,check=True,text=True).stdout
    checked=0;gauges=["md5\tdeclared_total\teffective_total\trank"]
    for s,line in zip(sections,output.splitlines(),strict=True):
        md,hold,edge,scratch,before,after,sbefore,safter,total,effective,rank,*src=line.split()
        gauges.append("\t".join([md,total,effective,rank]))
        rows=[[float(item.split(",")[0]),int(item.split(",")[1])] for item in src]
        assert md==s["chart"] and int(hold)==s["ln_held_mask"] and int(edge)==int(scratch)==0
        assert [int(before),int(after)]==s["key_heads_halfsecond"]
        assert [int(sbefore),int(safter)]==s["scratch_heads_halfsecond"]
        assert rows==s["all_rows"] and [[t,k&s["voice_mask"]] for t,k in rows if k&s["voice_mask"]]==s["voice_rows"]
        assert sum(k.bit_count() for _,k in rows)==s["whole_key_heads"]
        assert sum((k&n).bit_count() for (_,k),(_,n) in zip(rows,rows[1:]))==s["whole_adjacent_rehits"]
        checked+=len(rows)
    gaps=[];bpm=[];context=[];scratch=[];phase=[];geometry=Counter()
    for pair in pairs:
        a,b=pair["left"],pair["right"]
        x,y=a["all_rows"],b["all_rows"]
        assert [r[1].bit_count() for r in x]==[r[1].bit_count() for r in y]
        for (at,_),(au,_),(bt,_),(bu,_) in zip(x,x[1:],y,y[1:]):
            dt1=au-at;dt2=bu-bt;gaps.append(100*(max(dt1,dt2)/min(dt1,dt2)-1))
        bpm.append(100*(max(a["bpm"],b["bpm"])/min(a["bpm"],b["bpm"])-1))
        phase.append(abs(a["playtime_fraction"]-b["playtime_fraction"]))
        context.extend(abs(i-j) for i,j in zip(a["key_heads_halfsecond"],b["key_heads_halfsecond"]))
        scratch.extend(abs(i-j) for i,j in zip(a["scratch_heads_halfsecond"],b["scratch_heads_halfsecond"]))
        for key,v in a["geometry"].items():
            delta=v["same_hand_exchange"]-b["geometry"][key]["same_hand_exchange"]
            geometry["positive" if delta>0 else "zero" if delta==0 else "negative"]+=1
        if pair["group"].endswith("isomorphic"):
            def column_signature(w):
                return sorted(tuple([bool(w["ln_held_mask"]&(1<<k))]+[bool(m&(1<<k)) for _,m in w["all_rows"]]) for k in range(7))
            assert column_signature(a)==column_signature(b)
    assert max(gaps)<=5.000001 and max(bpm)<=6.000001 and max(phase)<=.250001 and max(context)<=4 and max(scratch)<=1
    result={"source_replayed":len(sections),"full_source_key_rows":checked,"checked_physical_conditions":sum(geometry.values()),
            "expanded_old_nontrain_family_overlap":len(roots & protected),"expanded_external_768_family_overlap":len(roots & external),
            "same_hand_change_direction":dict(geometry),"maximum_aligned_gap_percent":max(gaps),
            "median_aligned_gap_percent":statistics.median(gaps),"maximum_bpm_difference_percent":max(bpm),
            "maximum_chart_position_difference":max(phase),"maximum_before_after_halfsecond_keys_difference":max(context),
            "maximum_before_after_halfsecond_scratch_difference":max(scratch),"pair_file_sha256":digest(out/"pairs.jsonl")}
    (out/"source-gauge.tsv").write_text("\n".join(gauges)+"\n")
    (out/"verification.json").write_text(json.dumps(result,indent=2)+"\n")
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("private","out","exe"):p.add_argument(n,type=Path)
    print(check(**vars(p.parse_args())))
