"""독립 C++ 시계와 동결 가격으로 단조·동치·그립 역할·동작 대조를 검증한다."""
import argparse
import csv
import gzip
import io
import json
from pathlib import Path
import subprocess

import numpy as np
from clocks import paths_for,sha,table

INPUTS=("short_handoff","chord_core","long_anchor")
AXES=("TECH","CHORD","JACK")
S_COLS=("tech_raw","chord_raw","jack_raw")


def cpp(binary,coef,base,features):
    pairs=np.column_stack((np.arange(len(base)),base,features))
    stream=io.StringIO()
    np.savetxt(stream,pairs,fmt=("%d",)+("%.17g",)*6)
    parsed=subprocess.check_output([binary,*map(str,coef)],input=stream.getvalue(),text=True)
    arr=np.loadtxt(io.StringIO(parsed),ndmin=2)
    assert np.array_equal(arr[:,0],np.arange(len(base))) and arr.shape==(len(base),4)
    return arr[:,1:]


def compare_speed(scores):
    delta=np.diff(scores,axis=2)
    return dict(charts=len(scores),pairs=int(delta.size),decrease=int((delta<0).sum()),
                equal=int((delta==0).sum()),minimum=float(delta.min()))


def run(private,version):
    root=private/"jackroles-20261204"
    v=root/"validation"/version
    data=root if version=="v1" else root/"v2"
    model=data/"model"
    if not (model/"frozen.json").exists():
        raise ValueError("사전 모델 동결이 필요합니다")
    spec=json.loads((model/"frozen.json").read_bytes())
    beta=np.array(spec["selected"]["roles"]["coefficients"])
    prices=root/"model/price"
    files,original,external,synth,legacy,patterns,bpms=paths_for(private)
    checks=json.loads((v/"clocks.json").read_bytes())
    with np.load(v/"features-at-speed.npz") as packed:
        keys=packed["md5"].tolist()
        features=packed["features"]
    ix={k:i for i,k in enumerate(keys)}
    raw_dir=root/"validation"
    with np.load(raw_dir/"s-synthetic.npz") as q:
        synthetic_rows=dict(zip(q["md5"].tolist(),q["axes"],strict=True))
        raw_speed=dict(zip(q["md5"].tolist(),q["speed"],strict=True))
    previous=private/"jackruns-20261204/validation/s-raw.npz"
    if sha(previous)!="a45f347009b163665b9ee11f8791f7947dfe7928ab0c9615f0d28e6b70eb93cb":
        raise ValueError("S 원시 여섯 배치 시계 지문 불일치")
    with np.load(previous) as q:
        raw_speed.update((k,val) for k,val in zip(q["md5"].tolist(),q["jack"],strict=True) if k in original or k in external)
    base_rows={r["md5"]:np.array([float(r[z]) for z in S_COLS]) for r in table(root/"baseline/raw-s.tsv")}
    base_rows.update(synthetic_rows)
    base=np.array([base_rows[k] for k in keys])
    pre=np.array([raw_speed[k] for k in keys])
    centered=features[:,0,1,:]
    warm=cpp(prices,beta,base,centered)
    pred={r["md5"]:np.array([float(r[z]) for z in AXES])
          for name in ("predictions.tsv","external-predictions.tsv") for r in table(model/name)}
    assert set(pred)==original|external
    delta=max(float(np.max(abs(warm[ix[k]]-vals))) for k,vals in pred.items())
    assert delta<1e-8
    owned={r["md5"]:np.array([float(r[z]) for z in INPUTS]) for r in table(data/"features.tsv")}
    center_error=max(float(np.max(abs(cost-centered[ix[k]]))) for k,cost in owned.items())
    assert center_error<1e-8
    flat=features.reshape(-1,3)
    s_clock=np.zeros_like(flat)
    s_clock[:,2]=pre.flatten()
    actual=cpp(prices,beta,s_clock,flat)[:,2].reshape(-1,6,3)
    per={}
    for name,kk in (("native",original),("external",external),("synthetic",synth)):
        idx=[ix[k] for k in sorted(kk)]
        per[name]=compare_speed(actual[idx])
        per[name]["max_JACK_change_vs_raw_S"]=float(abs(actual[idx]-pre[idx]).max())
    old_steps=[]
    for pattern in patterns:
        levels=[actual[ix[legacy[pattern,bpm]],:,1] for bpm in bpms]
        old_steps.extend(np.diff(levels,axis=0).flatten())
    per["legacy"]=dict(pairs=len(old_steps),decrease=int(np.sum(np.array(old_steps)<0)),
                       equal=int(np.sum(np.array(old_steps)==0)),minimum=float(min(old_steps)))
    assert per["legacy"]["pairs"]==468
    met={}
    with gzip.open(v/"condition-layouts.tsv.gz","rt") as f:
        for r in csv.reader(f,delimiter="\t"):
            if r[1]!="1234567" or float(r[3])!=1:
                continue
            met.setdefault(r[0],[]).append(([float(x) for x in r[4:7]],[int(x) for x in r[7:10]]))
    results=[]
    cases=json.loads((raw_dir/"cases.json").read_bytes())
    for row in cases:
        id_=row["md5"];a=ix[id_]; values=met[id_]
        assert len(values)==12 and all(v[1]==values[0][1] for v in values)
        rec={"case":row["case"],"hz":row["hz"],"rows":row["rows"],"heads":row["heads"],"total":row["total"],"rank":row["rank"]}
        for j,(feature,ax) in enumerate(zip(INPUTS,AXES,strict=True)):
            rec[feature]=centered[a,j];rec[feature+"_events"]=values[0][1][j]
            rec[feature+"_keyboard_range"]=np.ptp([v[0][j] for v in values[::2]])
            rec[feature+"_controller_range"]=np.ptp([v[0][j] for v in values[1::2]])
            rec["s_"+ax]=base[a,j];rec["candidate_"+ax]=warm[a,j]
        results.append(rec)
    by={r["case"]:r for r in results}
    for hz in (6,12,24):
        def val(label):return by[label+"-"+str(hz)]
        assert val("handoff2")["short_handoff_events"]==59 and val("handoff3")["short_handoff_events"]==39
        assert val("solo_long")["long_anchor_events"]==117 and val("solo_long")["chord_core_events"]==0
        assert all(val(name)[tag]==0 for name in ("solo_trill","disjoint","triple_disjoint","one_tap") for tag in INPUTS)
        assert val("fixed_chord")["chord_core_events"]==119 and val("fixed_chord")["long_anchor_events"]==234
        assert val("rotate_common")["chord_core_events"]==0 and val("rotate_common")["short_handoff_events"]>0
        assert val("triple_common2")["chord_core_events"]==119 and val("triple_common2")["short_handoff_events"]>0
        expected=219 if version=="v1" else 117
        assert val("anchored_chord")["long_anchor_events"]==expected
    for fields in [("notation-120","notation-240"),("hold-keytap","hold-keyln"),
                   ("hold-scratchtap","hold-scratchln"),("hold-none","hold-scratchtap")]:
        for tag in INPUTS:assert abs(by[fields[0]][tag]-by[fields[1]][tag])<1e-8
    g=[r for r in results if r["case"].startswith("gauge-")]
    for field in INPUTS:assert np.ptp([r[field] for r in g])==0
    with (v/"synthetic.tsv").open("w") as f:
        writer=csv.DictWriter(f,list(results[0]),delimiter="\t",lineterminator="\n")
        writer.writeheader();writer.writerows(results)
    report=dict(version=version,coefficients=dict(zip(AXES,beta.tolist(),strict=True)),speed=per,clocks=checks,
                native_cpp_frozen_max=delta,feature_replay_max=center_error,s_clock_sha256=sha(previous),
                pure_speed_examples=3,physical_conditions=len(results),unique_synthetic=len(synth),
                frozen_sha256=sha(model/"frozen.json"),candidate_values=3*len(pred))
    (v/"physical.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("private",type=Path);a.add_argument("--version",choices=["v1","v2"],required=True)
    p=a.parse_args()
    run(p.private.resolve(),p.version)
