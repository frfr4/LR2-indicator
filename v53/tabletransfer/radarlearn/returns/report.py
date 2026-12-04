"""개별 차분·원곡·표식을 제외한 동결 계수, 실험·회귀 집계만 공개한다."""
import argparse
import json
from pathlib import Path
from extract import AXES,HERE,rows,sha,write

def export(private,target):
    work=private/'radarlearn-20261204/returns'
    read=lambda n:json.loads((work/n).read_text())
    f=read('frozen.json'); audit=read('audit.json'); ext=read('external-manifest.json')
    native=private/'radarlearn-20261204/data/external/native.tsv'
    src={r['md5']:r for r in rows(native)}
    cand=rows(work/'external-predictions.tsv')
    if set(src)!={r['md5'] for r in cand} or len(cand)!=ext['charts']:raise ValueError('외부 원본 불일치')
    diff=sum(float(r[name])!=float(src[r['md5']]['axis_'+name.lower().replace('-','')]) for r in cand for name in AXES if name!='JACK')
    if diff:raise ValueError('고정한 외부 타축 변경')
    fits=[json.loads(v) for v in (work/'fits'/f['version']/'trials.jsonl').read_text().splitlines()]
    if not (len(fits)==f['search_fits']==len({tuple(v['b']) for v in fits})):raise ValueError('학습 횟수 불일치')
    public={k:f[k] for k in ('weights','selection_grid','training_families','train_rows','select_rows','search_fits','full_fit','oof_fits','synthetic_train_pairs','synthetic_select_pairs','synthetic_audit_pairs','train_baseline','train','select_baseline','select','synthetic_audit','version','raw_prediction_sha256','native_sha256')}
    public.update(solver_iterations=sum(v['iterations'] for v in fits),unique_search_fits=len(fits),
                  oof_train_local_scaling=read('oof-local-check.json'),regression=audit,
                  external_predict_only={'count':len(cand),'native_sha256':sha(native),'predictions_sha256':sha(work/'external-predictions.tsv'),'unchanged_other_axis_values':len(cand)*7,'differences':diff})
    write(target,public)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path)
    p.add_argument('--output',type=Path,default=HERE/'results.json');a=p.parse_args()
    export(a.private,a.output)
