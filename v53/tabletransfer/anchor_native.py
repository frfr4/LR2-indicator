"""동결된 바깥 계수만 공개 C++로 보내 원곡군 OOF 전수 계산과 엄격 구간을 확인한다."""
import argparse
import io
import json
from pathlib import Path
import struct
import subprocess
import tempfile

import numpy as np
from learn import resolve,sha,write_json
import lamp_intervals as lamps

HERE=Path(__file__).resolve().parent
FIELDS=('teacher_komasan','teacher_walkure2020','matched','candidate')


def rounded(a):
    return np.sign(a)*np.floor(abs(a)*100+.5)


def invoke(exe,teacher,adapter,S,x,gauge):
    d=io.BytesIO()
    def put(a):
        d.write(np.asarray(a,dtype='<f8',order='C').tobytes())
    d.write(struct.pack('<IIII',228,48,len(x),gauge))
    for model,names in [(teacher,('raw_mean','raw_sd','bank','bias','relu_mean','relu_sd','coef','center','response_mean','response_sd')),
                        (adapter,('smean','ssd','remove','mean','sd','matched','adjusted'))]:
        with np.load(model,allow_pickle=False) as f:
            for name in names:
                put(f[name])
    put(np.column_stack((S,x)))
    data=subprocess.run([exe],input=d.getvalue(),stdout=subprocess.PIPE,check=True).stdout
    values=np.frombuffer(data,dtype='<f8').reshape(len(x),2,len(FIELDS))
    return values[:,0],values[:,1]


def bins(truth,pred):
    rows={}
    y=rounded(truth)
    for name,band in [('below25',y<2500),('25to28',(2500<=y)&(y<=2800)),('above28',y>2800)]:
        v=band & np.isfinite(y) & np.isfinite(pred).all(axis=1)
        e=abs(rounded(pred[v])-y[v,None])/100
        out={}
        for j,arm in enumerate(('S','matched','candidate')):
            q=e[:,j]
            threshold=.30 if name=='below25' else .20
            out[arm]=dict(mae=float(q.mean()),median=float(np.median(q)),p90=float(np.quantile(q,.9)),worst=float(q.max()),
                          strict=int((q<threshold).sum()) if name!='above28' else None) if len(q) else None
        rows[name]=dict(n=int(v.sum()),model=out)
    return rows


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('root','job','entries','output'):
        ap.add_argument(name,type=Path)
    a=ap.parse_args()
    groups,_,_,split,aliases,raw=resolve(a.root)
    record=json.loads((a.job/'result.json').read_text())
    d=json.loads((a.job.parent/'identity.json').read_text())
    if d['native']!=sha(a.root/'native.tsv') or d['split']!=sha(a.root/'splits.tsv'):
        raise ValueError('입력·분할 지문 불일치')
    report=dict(frozen=record['identity'],compiler=subprocess.check_output(['c++','--version'],text=True).splitlines()[0],
                native_code=sha(HERE/'anchor_native.cpp'),input_sha=d['native'],protected_charts=0,new_fits=0,replications={})
    cols=d['physics']
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/'anchor'
        subprocess.run(['c++','-O2','-ffp-contract=off','-std=c++17',str(HERE/'anchor_native.cpp'),'-o',str(exe)],check=True)
        for rep in ('select','confirm'):
            with np.load(a.job/(rep+'-oof.npz'),allow_pickle=False) as f:
                md=f['md5']
                expected=f['scores']
            if any(split[k]['role'] not in ('historical_train','new_train') for k in md):
                raise ValueError('보호 차분이 들어왔습니다')
            index={k:i for i,k in enumerate(md)}
            if len(index)!=len(md):
                raise ValueError('중복 OOF')
            official={k:index[k] for k in md}
            truth,_,_=lamps.labels(json.loads(a.entries.read_text()),a.root/'komasan',official,len(md))
            coverage=np.zeros((len(md),2),int)
            maxima=np.zeros((2,4))
            display=np.zeros((2,4),int)
            seen=np.zeros(len(md),int)
            for fold in range(4):
                tag=rep+str(fold)
                with np.load(a.root/'nested-s'/(tag+'.npz'),allow_pickle=False) as s:
                    held=s['val']
                    source_md=s['md5'][held]
                    base=s['base'][held]
                with np.load(a.job.parent/(tag+'-teachers.npz'),allow_pickle=False) as t:
                    m={k:i for i,k in enumerate(t['md5'])}
                    ids=[m[groups[aliases[k]]] for k in source_md]
                    ref_heads=t['pred'][ids]
                idx=np.array([index[k] for k in source_md])
                seen[idx]+=1
                for j,gauge in enumerate(('easy','hard')):
                    choose=np.isfinite(expected[idx,j,:]).all(axis=1)
                    active=idx[choose]
                    source=[raw[aliases[k]] for k in source_md[choose]]
                    gauge_key='gauge_gain' if j==0 else 'gauge_poor'
                    x=np.asarray([[float(r[k]) for k in [*cols,gauge_key]] for r in source])
                    reference=np.column_stack((ref_heads[choose,j],expected[active,j,1:]))
                    native,native_cents=invoke(exe,a.job.parent/(tag+'-outer-'+gauge+'.npz'),
                                  a.job/(tag+'-'+gauge+'-adapter.npz'),base[choose,j],x,j)
                    maxima[j]=np.maximum(maxima[j],abs(reference-native).max(0))
                    display[j]+=(rounded(reference)!=native_cents).sum(0)
                    coverage[active,j]+=1
            if not (seen==1).all() or np.any(coverage>1) or not np.array_equal(coverage>0,np.isfinite(expected).all(axis=2)):
                raise ValueError('검산 차분 분모 불일치')
            if np.max(maxima)>1e-8 or np.any(display):
                raise ValueError('C++ 수치 허용오차 초과')
            report['replications'][rep]=dict(charts=len(md),gauges={
                g:dict(valid=int(coverage[:,j].sum()),max_abs=dict(zip(FIELDS,map(float,maxima[j]))),
                       display_mismatches=dict(zip(FIELDS,map(int,display[j]))),bands=bins(truth[:,j],expected[:,j])) for j,g in enumerate(('easy','hard'))})
    if a.output.exists() and json.loads(a.output.read_text())!=report:
        raise ValueError('기존 집계와 다릅니다. 새 파일을 지정하세요')
    write_json(a.output,report)
    print('C++ 2개 원곡분할 동결 연구식 검산 통과')


if __name__=='__main__':
    main()
