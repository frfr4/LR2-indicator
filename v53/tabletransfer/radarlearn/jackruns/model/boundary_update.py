"""경계 정밀도 수정 전후의 실제 입력을 비교한 뒤 필요한 적합 체크포인트만 다시 계산한다."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from train import FEATURES, HERE, MODES, TYPES, inputs, predict, read, sha, write

import numpy as np


def physical(path,keys):
    by={r["md5"]:r for r in read(path)}
    if set(by)!=set(keys):raise ValueError("원본 목록 변경")
    return np.array([[float(by[k][n]) for n in FEATURES] for k in keys])


def changed(x,y):
    return np.any(x!=y,axis=1)


def link(src,dest):
    if not dest.exists():dest.symlink_to(src,target_is_directory=src.is_dir())


def run(private):
    os.umask(0o077)
    root=private/"jackruns-20261204"
    old=root/"pre-boundary-fix"
    out=root/"model"
    if not (old/"model/frozen.json").is_file():raise ValueError("경계 수정 전 동결 사본 누락")
    old_info=json.loads((old/"model/frozen.json").read_text())
    keys,now,raw,axis,ti,si,train,select,parts,identity,border=inputs(private)
    before={
        "length":physical(old/"features.tsv",keys),
        "shuffle":physical(old/"shuffle.tsv",keys),
        "scale":now["scale"],
    }
    before["pooled"]=np.sum(before["length"].reshape(-1,4,len(TYPES))**4,axis=1)**.25
    for source,f in (("features.tsv","features.tsv"),("shuffle.tsv","shuffle.tsv")):
        key="jackruns-20261204/"+source
        if sha(old/f)!=old_info["inputs"][key]:raise ValueError("수정 전 물리 입력 해시 불일치")
    unstable=["jackruns-20261204/features.tsv","jackruns-20261204/shuffle.tsv"]
    if any(old_info["inputs"][name]!=value for name,value in identity.items() if name not in unstable):
        raise ValueError("경계 외의 학습 입력·소스가 달라졌습니다")
    version=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    stage=root/"boundary-replay"/version
    rstage=stage/"jackruns-20261204"
    model=rstage/"model"
    fits=model/"fits"
    fits.mkdir(parents=True,exist_ok=True)
    for name in ("tabletransfer","radarlearn-20261204"):link(private/name,stage/name)
    for name in ("features.tsv","shuffle.tsv","alternation"):link(root/name,rstage/name)
    link(old/"model/external-raw.tsv",model/"external-raw.tsv")
    write(model/"identity.json",identity)
    metrics={}
    area={}
    for mode in MODES:
        dif=changed(before[mode],now[mode])
        train_changed=bool(dif[ti].any())
        sel_changed=bool(dif[si].any())
        area[mode]=dict(all_rows=int(dif.sum()),historical=int(dif[:6420].sum()),external=int(dif[6420:].sum()),
                        train=int(dif[ti].sum()),select=int(dif[si].sum()),
                        train_changed_by_fold=[int(dif[group.ii].sum()) for group,test in parts])
        if train_changed:
            # 각 파일이 4개 OOF와 전체 적합을 함께 보존한다. 실제로 바뀐 훈련 입력 파일만 다시 만든다.
            metrics[mode]=dict(refit_configurations=24,refit_fold_or_full=120,unchanged_configurations=0,selection_only=0)
            continue
        metrics[mode]=dict(refit_configurations=0,refit_fold_or_full=0,
                           unchanged_configurations=0 if sel_changed else 24,selection_only=24 if sel_changed else 0)
        for i in range(24):
            record=old/"model/fits"/(mode+"-"+str(i)+".json")
            dest=fits/record.name
            if sel_changed:
                rec=json.loads(record.read_text())
                rec["select"]=select.metrics(predict(np.array(rec["coefficient"]),now[mode][si],raw[si]))
                write(dest,rec)
            elif not dest.is_file():shutil.copy2(record,dest)
    # 이전에도 사용한 동일 train.py가 결정·계수·가격을 재생성한다.
    subprocess.run([sys.executable,"-B",str(HERE/"train.py"),str(stage)],check=True)
    subprocess.run([sys.executable,"-B",str(HERE/"check.py"),str(stage),str(out/"price")],check=True)
    new=json.loads((model/"frozen.json").read_text())
    old_rows=read(old/"model/predictions.tsv")+read(old/"model/external-predictions.tsv")
    new_rows=read(model/"predictions.tsv")+read(model/"external-predictions.tsv")
    if [r["md5"] for r in old_rows]!=[r["md5"] for r in new_rows]:raise ValueError("추론 MD5 변경")
    delta=np.array([float(b["JACK"])-float(a["JACK"]) for a,b in zip(old_rows,new_rows)])
    shown=np.array([int(np.floor(100*float(a["JACK"])+.5))!=int(np.floor(100*float(b["JACK"])+.5)) for a,b in zip(old_rows,new_rows)])
    for a,b in zip(old_rows,new_rows):
        if any(a[k]!=b[k] for k in a if k!="JACK"):raise ValueError("다른 축 변경")
    affected=sum(v["refit_configurations"] for v in metrics.values())
    report=dict(before_frozen_sha=sha(old/"model/frozen.json"),after_frozen_sha=sha(model/"frozen.json"),
                before_source={k:old_info["inputs"][k] for k in unstable},after_source={k:identity[k] for k in unstable},
                retained_rule_sha=sha(HERE/"protocol.md"),prior_configurations=96,previous_actual_fits=480,
                new_hypotheses=0,updated_input_configurations=affected,corrected_actual_refits=5*affected,
                reused_original_configurations=96-affected,by_mode_input_changes=area,checkpoint_actions=metrics,
                previous_selected={k:v["id"] for k,v in old_info["selected"].items()},
                corrected_selected={k:v["id"] for k,v in new["selected"].items()},
                previous_development_pass=old_info["development_pass"],corrected_development_pass=new["development_pass"],
                changed_raw_predictions=int(np.sum(delta!=0)),changed_display_predictions=int(shown.sum()),
                maximum_absolute_raw_prediction_change=float(abs(delta).max()),other_axes_changed=0)
    write(model/"boundary-revision.json",report)
    for label in ("fits","identity.json","settings.tsv","coefficients.tsv","predictions.tsv","external-predictions.tsv",
                  "checks.json","short-pairs.tsv","boundary-revision.json","frozen.json"):
        src=model/label
        if src.is_dir(): files=list(src.glob("*.json"))
        else:files=[src]
        for f in files:
            dest=out/f.relative_to(model)
            if dest.is_file() and sha(f)==sha(dest):continue
            partial=dest.with_suffix(".new")
            shutil.copy2(f,partial)
            partial.replace(dest)
    print(json.dumps(report,ensure_ascii=False))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    run(p.parse_args().private.resolve())
