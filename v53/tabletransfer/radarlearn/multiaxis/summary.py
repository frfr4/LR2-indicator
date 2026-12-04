"""가림 정답을 사용하지 않는 개발·선발 단계와 회차별 지문을 공개 집계한다."""
import argparse
import gzip
import json
from pathlib import Path
import numpy as np

from data import AXES,HERE,load,sha,write
from model import estimate,metric,predict


def report(private,out):
    own=private/'radarlearn-20261204/multiaxis'
    fr=json.loads((own/'frozen.json').read_bytes());best=fr['choice']
    d=load(private,['train','select'])
    train=d['role']=='train';sel=d['role']=='select'
    model=estimate(d,train,best['params'])
    baseline=dict(model)
    baseline['coef']=[[1.,0.,0.,0.] for _ in range(5)]
    steps={}
    for name,mod in [('S',baseline),('candidate',model)]:
        score,parts=metric(d,sel,mod,predict(d,mod))
        steps[name]=dict(composite=score,peak_mae=parts[0],positive_gap=parts[1],mention_gap=parts[2],pair_gap=parts[3])
    assert abs(steps['candidate']['composite']-best['value'])<1e-9
    output=[]
    for i in range(512):
        row=json.loads((own/'fits'/fr['run_digest']/f'{i:04d}.json').read_bytes())
        output.append(f"{i}\t{row['loss']:.11g}\t{row['fp']}\n")
    hist=('id\ttrain_oof_loss\ttrain_oof_sha256\n'+''.join(output)).encode()
    (out/'trials.tsv.gz').write_bytes(gzip.compress(hist,mtime=0))
    groups={}
    for role in ('train','select'):
        m=d['role']==role
        groups[role]=dict(charts=int(sum(m)),families=int(len(set(d['family'][m]))),
                          public_hard=int(np.isfinite(d['hard'][m]).sum()),
                          annotated_strong_by_axis=dict(zip(AXES,map(int,(d['label'][m]>=2).sum(0)))),
                          only_mention_by_axis=dict(zip(AXES,map(int,(d['label'][m]==1).sum(0)))))
    result=dict(run_digest=fr['run_digest'],frozen_sha256=sha(own/'frozen.json'),prediction_sha256=sha(own/'predictions.tsv'),
                source_sha256=fr['input_sha256'],select_metrics=steps,choice_id=best['i'],choice_params=best['params'],
                deployed_research_model=fr['model'],source_counts=groups,configs=512,distinct_oof=fr['unique_train_oof'],
                axis_fits=[fr[k] for k in ('fold_axis_fits','select_axis_fits','final_axis_fits')],
                point_definition=['S축 양의 배율','동작1','동작2','동작3'],decision='연구 후보 동결, 제품 S 유지')
    write(out/'result.json',result)
    print(json.dumps(steps))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args();report(a.private.resolve(),a.out.resolve())
