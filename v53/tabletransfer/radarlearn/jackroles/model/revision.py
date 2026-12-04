"""축 재타 추출 교정 후 훈련값이 바뀐 축만 같은 목적함수로 재적합한다."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path

import numpy as np

import train as t


def column_fingerprint(v):
    return hashlib.sha256(np.asarray(v, dtype="<f8").tobytes()).hexdigest()


def refit(old, new, coef, panel, base, ridge):
    changed = [j for j in range(len(t.ROLES))
               if column_fingerprint(old[panel.ix, j]) != column_fingerprint(new[panel.ix, j])]
    # 동일 목적함수의 fit은 특징 RMS=0인 축을 계산하지 않는다.
    active = np.zeros_like(new)
    active[:, changed] = new[:, changed]
    updated, count = t.fit(panel, active, base, ridge)
    if count != len(changed):
        raise ValueError("교정된 축의 학습 데이터 또는 실물 대응쌍이 없다")
    result = list(coef)
    for j in changed:
        result[j] = updated[j]
    return result, changed


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("private", type=Path)
    args = ap.parse_args()
    os.umask(0o077)
    private = args.private.resolve()
    root = private / "jackroles-20261204"
    out = root / "v2/model"
    (out/"fits").mkdir(parents=True, exist_ok=True)
    lock = (out / "lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    keys, family, context, tags, ti, si, motion, base, hashes = t.data(private)
    prev = root/"model"
    previous = json.loads((prev/"frozen.json").read_bytes())
    if previous["input_sha256"] != hashes or t.legacy.sha(prev/"frozen.json") != t.legacy.sha(t.HERE/"frozen.json"):
        raise ValueError("원본 v1 동결 자료 변경")
    f = root/"v2/features.tsv"
    by = {r["md5"]: r for r in t.legacy.read(f)}
    if set(by) != set(keys):
        raise ValueError("v2 원본 결측")
    new = np.array([[float(by[m][k]) for k in t.ROLES] for m in keys])
    if not np.isfinite(new).all() or (new < 0).any() or not np.array_equal(motion[:,:2], new[:,:2]):
        raise ValueError("v2 범위 밖 물리 입력 변경")
    identity = {"v1":t.legacy.sha(prev/"frozen.json"), "v2_features":t.legacy.sha(f),
                "revision":t.legacy.sha(Path(__file__)), "v1_input_sha256":hashes}
    if (out/"identity.json").is_file() and json.loads((out/"identity.json").read_bytes()) != identity:
        raise ValueError("재개 지문 불일치")
    t.legacy.write(out/"identity.json", identity)
    def panel(ix):
        return t.Panel(ix, family, context, base, tags)
    groups = np.array([t.hash_fold(family[i]) for i in ti])
    subsets = [(panel(ti[groups != j]), ti[groups == j]) for j in range(4)]
    val = [panel(test) for _,test in subsets]
    oof, train, select = panel(ti), panel(ti), panel(si)
    oof.pairs = [np.concatenate([p.pairs[j] for p in val]) for j in range(3)]
    def inputs_for(mode, x):
        return x if mode == "roles" else np.repeat(np.sqrt((x*x).mean(axis=1,keepdims=True)),3,axis=1)
    report = []
    for mode in ("roles","pooled"):
        x, y = inputs_for(mode,motion), inputs_for(mode,new)
        for rid,ridge in enumerate(t.REGULARIZATION):
            filename=f"{mode}-{rid}.json"
            orig=json.loads((prev/"fits"/filename).read_bytes())
            cp=out/"fits"/filename
            if cp.is_file():
                report.append(json.loads(cp.read_bytes()))
                continue
            preds=base.copy()
            fold_beta, changed = [], []
            for i,(sub,test) in enumerate(subsets):
                beta, changed_axes = refit(x,y,orig["fold_coefficients"][i],sub,base,ridge)
                preds[test]=t.price(base[test],y[test],beta)
                fold_beta.append(beta)
                changed.append(changed_axes)
            beta, all_changed = refit(x,y,orig["coefficients"],train,base,ridge)
            pred=t.price(base,y,beta)
            row = dict(mode=mode,ridge=ridge,coefficients=beta,fold_coefficients=fold_beta,
                       axis_refits_by_fold=changed,full_axis_refits=all_changed,
                       oof=oof.report(preds),select=select.report(pred))
            t.legacy.write(cp,row)
            report.append(row)
    chosen = {m:min((r for r in report if r["mode"]==m),key=lambda r:(r["oof"]["macro"],-r["ridge"]))
              for m in ("roles","pooled")}
    chosen_role=chosen["roles"]
    base_report={"oof":oof.report(base),"select":select.report(base)}
    if previous["baseline"] != base_report:
        raise ValueError("공통 원곡 분할 또는 기본 S 지표 변경")
    gates={}
    for split,s in base_report.items():
        r=chosen_role[split]
        gates[split]={"macro_beats_s":r["macro"]<s["macro"]-1e-12,
                      "macro_beats_pooled":r["macro"]<chosen["pooled"][split]["macro"]-1e-12,
                      "specialist_retained":r["specialist_top2"]>=s["specialist_top2"]-1e-12,
                      **{n+"_nonworse":r[n]["loss"]<=s[n]["loss"]+1e-12 for n in t.ROLES}}
    scores=t.price(base,new,chosen_role["coefficients"])
    rows=[dict(md5=k,**dict(zip(t.AXES,(format(float(v),".17g") for v in z)))) for k,z in zip(keys,scores)]
    outputs={}
    for name,subset in (("predictions.tsv",rows[:6420]),("external-predictions.tsv",rows[6420:]),
                        ("predictions-all.tsv",rows)):
        t.legacy.table(out/name,["md5",*t.AXES],subset)
        outputs[name]=t.legacy.sha(out/name)
    actual={mode:{"oof":sum(sum(map(len,r["axis_refits_by_fold"])) for r in report if r["mode"]==mode),
                  "full":sum(len(r["full_axis_refits"]) for r in report if r["mode"]==mode)}
            for mode in chosen}
    diff=motion[:,2]!=new[:,2]
    summary=dict(identity=identity,new_settings=0,settings_replayed=len(report),actual_refits=actual,
                 unchanged_axis_checkpoints_reused=120-sum(v["oof"]+v["full"] for v in actual.values()),
                 raw_changed_charts=int(diff.sum()),train_changed_charts=int(diff[ti].sum()),
                 select_changed_charts=int(diff[si].sum()),selected=chosen,baseline=base_report,
                 development_gates=gates, development_pass=all(all(v.values()) for v in gates.values()), predictions=outputs,
                 same_as_v1_predictions=outputs==previous["predictions"])
    t.legacy.write(out/"frozen.json",summary)
    lines=[dict(mode=r["mode"],ridge=r["ridge"],new_oof=sum(map(len,r["axis_refits_by_fold"])),
                new_full=len(r["full_axis_refits"]),oof_loss=r["oof"]["macro"],select_loss=r["select"]["macro"],
                **dict(zip(t.ROLES,r["coefficients"]))) for r in report]
    t.legacy.table(out/"settings.tsv",list(lines[0]),lines)
    print(json.dumps({k:summary[k] for k in ("raw_changed_charts","actual_refits","development_pass","same_as_v1_predictions")}))
if __name__=="__main__":
    main()
