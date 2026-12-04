"""공개 2×2 표를 검산하고, 원본 지정 시 별도 비트셋 방식의 기존 집계기로 대조한다."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent


def verify(obs=None):
    r=json.loads((HERE/"result.json").read_text())
    m=r["membership"]
    assert m["in_one"]+m["in_two"]+m["in_all_three"]==m["union"]==7764
    assert m["in_one"]+2*m["in_two"]+3*m["in_all_three"]==m["pair_memberships"]==sum(m["common_by_pair"])
    for key,gauges in r["comparisons"].items():
        for lamp,t in gauges.items():
            assert t["common"]==sum(t[k] for k in ("both","neither","A_only","B_only"))
            assert t["discordant"]==t["A_only"]+t["B_only"]
            assert t["common"]==m["common_by_pair"][int(key)-1]
            for k in ("A_only","B_only","both","neither","common"):
                assert t[k]==sum(v[k] for v in r["strata"][key][lamp].values())
                assert r["near_both_public_levels"][key][lamp][k]<=t[k]
            n=r["nearby"][key][lamp]
            assert n["nominal"]==12 and n["adequate"]==sum(n[k] for k in ("A_harder","B_harder","same"))
        assert gauges["HARD"]["both"]<=gauges["EASY"]["both"]
        assert gauges["EASY"]["neither"]<=gauges["HARD"]["neither"]
    j=r["explicit_summary"]
    assert j==dict(judgments=5,pairs=3,agrees=3,opposes=2,best_tie=0)
    # 차분·BEST 재생으로 얻은 부분은 개인 비교를 정정하기 전과 바이트 단위로 같다.
    measurement={k:v for k,v in r.items() if k!="explicit_summary"}
    canonical=json.dumps(measurement,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
    assert hashlib.sha256(canonical).hexdigest()=="1dd15c68df1739ba046bcfa707b714cf9f95b5e95e8603f1a88949794b0136ee"
    if obs is not None:
        import numpy as np
        sys.path.insert(0,str(HERE.parents[3]/"pairloss"))
        from evidence import packed_records,counts
        md=np.array(re.findall(r"md5=([a-f0-9]{32})",(HERE.parents[1]/"게이지비교.md").read_text()))
        packed=packed_records(md,obs,np.ones(len(md),bool))
        t=counts((np.array([0,2,4]),np.array([1,3,5])),packed)
        for k,row in enumerate(t,1):
            gauges=r["comparisons"][str(k)]
            assert row.tolist()==[gauges["EASY"]["common"],gauges["EASY"]["A_only"],
                 gauges["EASY"]["B_only"],gauges["HARD"]["A_only"],gauges["HARD"]["B_only"]]
        print("기존 독립 비트셋과 양쪽 관측 및 게이지별 한쪽만 달성한 15개 셀 일치")
    print("세 쌍·두 게이지, 중복 선수, 비교 확정 분모, 36개 이웃 분모 검산 완료")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("observations",nargs="?",type=Path)
    verify(p.parse_args().observations)
