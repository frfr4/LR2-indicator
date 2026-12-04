"""보관된 예측으로 공개표 오차를 재계산하고 S 잔차와 보조자료가 가한 변화량을 대조한다."""
import argparse
import json
from pathlib import Path

import numpy as np
from lamp_intervals import HERE, LAMPS, SOURCES, encoded, score, sha


def verify(job):
    public=json.loads((HERE/"results/intervals.json").read_bytes())
    if public!=json.loads((job/"result.json").read_bytes()) or sha(job/"final0.json")!=public["weights_sha256"]:
        raise ValueError("동결 기록 또는 계수 해시 불일치")
    report={}
    for rep in ("select","confirm"):
        block=public["partitions"][rep]
        with np.load(job/(rep+"-oof.npz"),allow_pickle=False) as data:
            y=data["y"];s=data["s"];base=data["base"]
            if score(y,base)!=block["primary_only"] or score(y,s)!=block["S_oof"]:
                raise ValueError("기준 모형 OOF 수치 불일치")
            report[rep]={}
            for src in SOURCES:
                candidate=data[src];delta=candidate-base
                if (score(y,candidate)!=block["comparisons"][src]["pooled"] or
                        score(y,s+candidate-base)!=block["comparisons"][src]["S_plus_difference"]):
                    raise ValueError("후보 OOF 수치 불일치")
                detail={}
                for j,lamp in enumerate(LAMPS):
                    residual=y[:,j]-s[:,j]
                    valid=np.isfinite(residual)&np.isfinite(delta[:,j])
                    correct=residual[valid];change=delta[valid,j]
                    detail[lamp]=dict(charts=len(correct),raw_error_reduced=int((abs(correct-change)<abs(correct)).sum()),
                                      mean_abs_change=float(abs(change).mean()),correlation=float(np.corrcoef(correct,change)[0,1]))
                report[rep][src]=detail
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("job",type=Path);p.add_argument("--check",action="store_true")
    a=p.parse_args();data=encoded(verify(a.job))
    if a.check:
        if data!=(HERE/"results/interval-residuals.json").read_bytes():raise ValueError("잔차 대조 불일치")
        print("개발 OOF 전수 재집계 및 잔차 대조 일치")
    else:print(data.decode(),end="")
