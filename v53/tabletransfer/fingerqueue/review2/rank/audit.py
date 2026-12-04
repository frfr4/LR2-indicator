"""추가 적합 없이 저장된 3개 계수의 정상조건·학습부 스케일·보류 오차 성분을 확인한다."""
import argparse
from collections import Counter
import json
from pathlib import Path

from run import FEATURES,HERE,records,write_once
import numpy as np
from scipy.special import expit


def audit(base, out):
    x,_,y,families=records(base)
    saved=json.loads((base/"rank/fits.json").read_text())
    assert saved["families"]==families
    opposing=Counter()
    maximum=0.
    for model in saved["models"]:
        train=model["training"];val=model["evaluation"]
        w=np.array(model["coefficient"]);den=np.array(model["scale"])
        v=np.log1p(x)
        direct=np.sqrt((v[train]**2).mean(axis=(0,1)))
        assert np.array_equal(den,np.where(direct>0,direct,1.))
        t=y[train,None]*(v[train,0]-v[train,1])/den
        gradient=w-np.mean(expit(-(t@w))[:,None]*t,axis=0)
        maximum=max(maximum,float(np.max(abs(gradient))))
        parts=(v[val,0]-v[val,1])/den*w
        assert np.allclose(parts.sum(axis=1),model["margins"],rtol=0.,atol=1e-14)
        if len(train)==1:
            assert not {families[j] for j in train}&{families[j] for j in val}
            oriented=y[val,None]*parts
            for score in oriented:
                if score.sum()<0:opposing[FEATURES[int(np.argmin(score))]]+=1
    assert maximum<=1e-12
    result=dict(checkpoints=len(saved["models"]),additional_fits=0,
                gradient_linf_max=maximum,held_error_largest_opposing_feature=dict(opposing),
                training_scaling_replayed=True)
    write_once(base/"rank/audit.json", result)
    if out:write_once(out,result)
    print("기존 계수 3개 훈련부 스케일·정상조건·보류 성분 일치. 추가 적합 0")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("base",type=Path)
    p.add_argument("--public",type=Path)
    a=p.parse_args()
    audit(a.base.resolve(), a.public.resolve() if a.public else None)
