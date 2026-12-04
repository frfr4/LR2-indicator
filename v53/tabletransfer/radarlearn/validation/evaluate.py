"""계열당 동결한 한 후보만 받아서 7키 레이더 공통 가림 평가를 수행한다."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import runpy

import numpy as np
from evidence import AXES, compare_labels
from panels import blind, historical, peak

HERE=Path(__file__).resolve().parent
TRACKS={'multiaxis':set(AXES), 'phrases':{'DELAY'}, 'returns':{'JACK'}, 'delta':{'TECH'}}
ROLES=('train','select','confirm','legacy_eval','blind30')


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def table(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f,delimiter='\t'))


def save_once(path,obj):
    if path.exists():
        if obj!=json.loads(path.read_bytes()):
            raise ValueError(f'기존 동결과 다른 자료 {path.name}')
        return
    temp=path.with_suffix('.partial')
    temp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    temp.replace(path)


def predictions(path,base,modifiable):
    rows=table(path)
    if {r['md5'] for r in rows}!=set(base) or len(rows)!=len(base):
        raise ValueError(f'{path.parent.name} 제출 MD5 모집단 오류')
    if list(rows[0])!=['md5',*AXES]:
        raise ValueError(f'{path.parent.name} 제출 열 오류')
    out={}
    for r in rows:
        k=r['md5']
        arr=np.array([float(r[a]) for a in AXES])
        if not np.isfinite(arr).all() or (arr<0).any():
            raise ValueError('축 점수 범위 오류')
        for j,a in enumerate(AXES):
            if a not in modifiable and abs(arr[j]-base[k][j])>1e-8:
                raise ValueError(f'선언하지 않은 축 변경 {a}')
        out[k]=arr
    return out


def data_inputs(private):
    ex=private/'radarlearn-20261204'
    d=ex/'data'
    raw=private/'tabletransfer/native.tsv'
    assert sha(raw)=='0f3c512166e7b4f457c8b049a2d7ec3986282fdd907c17190ce03fa88494391d'
    assert sha(d/'charts.tsv')=='febac32b584b4abfb112b6b84480632edf11782f823efc500c423e616c2d5348'
    base={r['md5']:np.array([float(r['axis_'+a.lower().replace('-','')]) for a in AXES]) for r in table(raw)}
    chart=table(d/'charts.tsv')
    family={r['md5']:r['family'] for r in chart}
    role={r['md5']:r['role'] for r in chart}
    assert set(base)==set(family)==set(role) and len(base)==6420
    return ex,d,base,family,role


def register(ex,base,name):
    folder=ex/name
    manifest=folder/'frozen.json'
    pred=folder/'predictions.tsv'
    json.loads(manifest.read_bytes())
    scores=predictions(pred,base,TRACKS[name])
    receipt={'frozen_sha256':sha(manifest),'predictions_sha256':sha(pred)}
    receipts=ex/'validation/receipts'
    receipts.mkdir(parents=True,exist_ok=True)
    save_once(receipts/(name+'.json'),receipt)
    return receipt,scores


def compare(private, rehearsal=False):
    ex,d,base,family,role=data_inputs(private)
    root=ex/'validation'
    root.mkdir(parents=True,exist_ok=True)
    models={'S':base}
    if not rehearsal:
        seal={}
        for name,axes in TRACKS.items():
            seal[name],models[name]=register(ex,base,name)
        seal['input_sha256']={'charts':sha(d/'charts.tsv'),'labels':sha(d/'labels.json'),
              'expanded_old_crosswalk':sha(d/'external/old-crosswalk.tsv'),
              **{r+'_'+f:sha(d/r/(f+'.tsv')) for r in ROLES for f in ('labels','hard')},
              **{f:sha(HERE/f) for f in ('protocol.md','evidence.py','panels.py','evaluate.py')}}
        save_once(root/'sealed.json',seal)
    # 재현 연습은 개발만 사용한다. confirm·기존 패널의 비교는 모든 계열 등록 뒤 실행한다.
    phases=('train','select') if rehearsal else ('confirm','confirm_expanded_families')
    expanded = family
    developed = set()
    if not rehearsal:
        cross=table(d/'external/old-crosswalk.tsv')
        assert len(cross)==len(family) and {r['md5'] for r in cross}==set(family)
        expanded={r['md5']:r['family'] for r in cross}
        developed={expanded[k] for k in role if role[k] in ('train','select')}
    fit_scale=runpy.run_path(str(HERE.parents[1]/'techgrip/fit.py'))['fit_scale']
    scale_rows=[r for r in table(d/'train/hard.tsv') if 3<=float(r['hard'])<=26]
    hard=np.array([float(r['hard']) for r in scale_rows])
    co=fit_scale(hard,np.array([base[r['md5']].max() for r in scale_rows]),
                 np.array([family[r['md5']] for r in scale_rows]))
    fixed=[] if rehearsal else table(private/'blind30-followup-20261204/techgrip/splits.tsv')
    results={}
    for name,model in models.items():
        result={}
        for phase in phases:
            source='confirm' if phase=='confirm_expanded_families' else phase
            labelled=table(d/source/'labels.tsv')
            if any(role.get(r['md5'])!=source for r in labelled):
                raise ValueError('표식이 해당 평가 분할에 속하지 않습니다.')
            targets={r['md5']:co[0]+co[1]*float(r['hard']) for r in table(d/source/'hard.tsv')}
            assert all(role[k]==source for k in targets)
            groups=family
            if source!=phase:
                groups=expanded
                labelled=[r for r in labelled if expanded[r['md5']] not in developed]
                targets={k:t for k,t in targets.items() if expanded[k] not in developed}
            result[phase]={'labels':compare_labels(labelled,base,model,groups),
                           'train_only_ruler_peak':peak(targets,base,model,groups)}
        delta=np.array([model[k]-v for k,v in sorted(base.items())])
        result['score_changes']={a:{'charts_changed':int(np.sum(np.abs(delta[:,j])>1e-8)),
                                    'mean_delta':float(delta[:,j].mean()),
                                    'min_delta':float(delta[:,j].min()),'max_delta':float(delta[:,j].max())}
                                 for j,a in enumerate(AXES)}
        result['top1_changed']=sum(set(np.flatnonzero(v==v.max()))!=set(np.flatnonzero(model[k]==model[k].max()))
                                   for k,v in base.items())
        if not rehearsal:
            result['historical']=historical(fixed,base,model,family)
            strict_old=[r for r in fixed if expanded[r['md5']] not in developed]
            result['historical_expanded_families']=historical(strict_old,base,model,expanded)
            result['blind30']=blind(private,base,model,family)
        results[name]=result
    output={'tracks':list(models),'native_charts':len(base),'ruler_fit_charts':len(scale_rows),
            'ruler_intercept_slope':co.tolist(),'results':results}
    target=root/('rehearsal.json' if rehearsal else 'comparison.json')
    save_once(target,output)
    print(target,sha(target),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private_root',type=Path)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--rehearsal',action='store_true')
    mode.add_argument('--register',choices=TRACKS)
    a=p.parse_args()
    private=a.private_root.resolve()
    if a.register:
        ex,d,base,family,role=data_inputs(private)
        receipt,_=register(ex,base,a.register)
        print(json.dumps(receipt))
    else:
        compare(private,a.rehearsal)
