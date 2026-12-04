"""짧은·긴·길이 불명·다른 입력의 문구 구분과 동결된 엄격 학습 파일을 확인한다."""
import argparse
import json
from pathlib import Path
from annotations import classify
from build import HERE,read,sha,groups,summaries

def kinds(s):return {(k,n) for k,n,_,_ in classify(s)}

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("private",type=Path,nargs="?")
    a=parser.parse_args()
    cases=[
        ("微縦連(2連打)",{("short_explicit","2")}),
        ("長い縦連",{("long_explicit","")}),
        ("縦連(3, 5)",{("vertical_unsized","")}),
        ("四連打",{("counted_four_plus","4")}),
        ("12連打",{("counted_four_plus","12")}),
        ("軸押し",{("anchor_action_unsized","")}),
        ("軸、縦連",{("anchor_unspecified",""),("vertical_unsized","")}),
        ("軸の縦連打",{("anchor_rehit_explicit","")}),
        ("同時押し",{("simultaneous_unsized","")}),
        ("2連打複合乱打",{("short_explicit","2")}),
        ("異なるレーンで2連打が交互",{("alternating_short_explicit",""),("short_explicit","2")}),
        ("2連打が交互",{("short_explicit","2")}),
        ("BPM188 横に広い乱打と同時押し 微縦",{("short_explicit",""),("simultaneous_unsized","")}),
        ("微縦連ではなく単押し",set()),("皿2連打",set()),("連打部分の速さ 130BPM",set()),
        ("155BPM 3連打",{("short_explicit","3")}),("BPM168 連打",set()),("BPM168連打",set()),("≡6 連打力を要するガチ押し",{("simultaneous_unsized","")}),
        ("縦連(2~4連打)",{("count_range_unspecified",""),("vertical_unsized","")}),("2連符",set()),("4鍵",set()),("16分の2連打",{("short_explicit","2")}),
    ]
    for s,v in cases: assert kinds(s)==v,(s,kinds(s),v)
    summary=json.loads((HERE/'train-summary.json').read_bytes())
    assert summary['charts']==2067 and summary['families']==1255 and summary['rows']==320
    assert summary['distinct_charts_by_kind']['short_explicit']==36
    if a.private:
        root=a.private.resolve()/'radarlearn-20261204'
        path=root/'jackruns/sources/train.tsv'
        rows=read(path);ids=groups(root/'data')['train']
        assert all(ids[r['md5']]==r['family'] for r in rows)
        assert sha(path)==summary['labels_sha256']
        q=summaries(rows,ids)
        assert all(v==summary[k] for k,v in q.items())
    print(f"문구 {len(cases)}개·엄격 학습 2,067차분 검산 통과")


if __name__=="__main__":main()
