"""새 원곡 중첩 분할에서 변속과 그립 동시 노출 1계수씩을 적합하고 두 분할로 판정한다."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import sys

os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
import numpy as np
from scipy.optimize import brentq
HERE=Path(__file__).resolve().parent
TT=HERE.parents[2]
sys.path.insert(0,str(TT))
from anchor_strict import targets
from anchor_native import rounded
from learn import records,weights,sha,write_json

ARMS=("aligned","mean")
GAUGES=("easy","hard")

def metrics(y, scores):
    true=rounded(y);estimate=rounded(scores)
    error=abs(estimate-true)
    gap=abs((estimate[:,1]-estimate[:,0])-(true[:,1]-true[:,0]))
    err=np.column_stack([error,gap])/100
    low=true<2500
    high=(true>=2500)&(true<=2800)
    hits=((low&(error<30)) | (high&(error<20)))
    return dict(n=np.isfinite(err).sum(axis=0).tolist(),mae=np.nanmean(err,axis=0).tolist(),
                median=np.nanmedian(err,axis=0).tolist(),p90=np.nanpercentile(err,90,axis=0).tolist(),
                p95=np.nanpercentile(err,95,axis=0).tolist(),worst=np.nanmax(err,axis=0).tolist(),
                eligible=(low|high).sum(axis=0).tolist(),hits=hits.sum(axis=0).tolist(),
                low_n=low.sum(axis=0).tolist(),low_hits=(hits&low).sum(axis=0).tolist(),
                upper_n=high.sum(axis=0).tolist(),upper_hits=(hits&high).sum(axis=0).tolist())

def fit(x,response,groups):
    w=weights(groups)
    scale=np.sqrt(w@(x*x))
    if scale==0:raise ValueError("훈련에 운동 노출 없음")
    u=x/scale
    def grad(b):
        err=u*b-response
        # Huber 미분. 최종 점수에 한도를 두지 않는다.
        return w@(u*np.clip(err,-1,1))+.5*b
    l,r=-1.,1.
    while grad(l)>0:l*=2
    while grad(r)<0:r*=2
    return float(brentq(grad,l,r,xtol=1.e-14)/scale)

def family_ci(y,s,c,groups):
    delta=abs(rounded(c)-rounded(y))-abs(rounded(s)-rounded(y))
    gaps=lambda a: (a[:,1]-a[:,0])
    gap_delta=abs(gaps(rounded(c))-gaps(rounded(y)))-abs(gaps(rounded(s))-gaps(rounded(y)))
    delta=np.column_stack([delta,gap_delta])/100
    rng=np.random.default_rng(120426)
    out=[]
    for col in range(3):
        x=delta[:,col];keep=np.isfinite(x)
        ids=sorted(set(groups[keep]));daily=np.array([x[(groups==g)&keep].mean() for g in ids])
        sim=np.mean(daily[rng.integers(len(ids),size=(4000,len(ids)))],axis=1)
        out.append(dict(family_mean_delta=daily.mean(),ci95=np.percentile(sim,[2.5,97.5]).tolist(),families=len(ids)))
    return out

def run(p):
    out=p/'review1-transfer-20261204';nested=out/'nested-s'
    features=records(out/'features.tsv')
    feature_doc=json.loads((out/'features.json').read_bytes())
    if sha(out/'features.tsv')!=feature_doc['features_sha256']:raise ValueError('특징 본문 변경')
    nm=json.loads((nested/'manifest.json').read_bytes())
    ref={}
    for tag,info in nm['splits'].items():
        f=nested/(tag+'.npz')
        if sha(f)!=info['sha256']:raise ValueError('중첩 분할 변경')
        with np.load(f) as d:ref[tag]={k:d[k] for k in ('md5','family','base','train','val')}
    keys,groups=(ref['final'][k] for k in ('md5','family'))
    if list(keys)!=[r['md5'] for r in features]:raise ValueError('특징 순서 불일치')
    for f in ref.values():
        if not np.array_equal(f['md5'],keys) or not np.array_equal(f['family'],groups) or set(groups[f['train']])&set(groups[f['val']]):
            raise ValueError('분할 누수')
    y=targets(p/'inputs/entries.json',keys,{r['md5']:r for r in records(p/'tabletransfer/splits.tsv')})
    if np.isfinite(y).sum(0).tolist()!=[nm['official_easy'],nm['official_hard']]:raise ValueError('공식 분모')
    signature={k:sha(path) for k,path in [('features',out/'features.tsv'),('nested',nested/'manifest.json'),
                   ('protocol',HERE/'protocol.md'),('fit',Path(__file__)),('baseline',HERE/'baseline.py'),
                   ('measure',HERE/'measure.cpp'),('entries',p/'inputs/entries.json'),('boundary',out/'boundary.json')]}
    digest=hashlib.sha256(json.dumps(signature,sort_keys=True).encode()).hexdigest()
    fits=out/'fits'/digest
    fits.mkdir(parents=True,exist_ok=True)
    data={arm:np.array([[float(r[arm+'_'+g]) for g in GAUGES] for r in features]) for arm in ARMS}
    exposed=data['aligned'][:,1]>0
    result={}
    def trained(arm,t):
        f=ref[t];path=fits/(arm+'-'+t+'.json')
        if not path.exists():
            b=[]
            for j in (0,1):
                m=f['train']&np.isfinite(y[:,j])
                b.append(fit(data[arm][m,j],y[m,j]-f['base'][m,j],groups[m]))
            write_json(path,dict(arm=arm,tag=t,physical_coefficients=b))
        return json.loads(path.read_text())['physical_coefficients']

    decisions={}
    for rep in ('select','confirm'):
        base=np.empty_like(y)
        pred={a:np.empty_like(y) for a in ARMS}
        seen=np.zeros(len(y),int)
        for i in range(4):
            tag=rep+str(i);f=ref[tag];val=f['val']
            base[val]=f['base'][val];seen[val]+=1
            for arm in ARMS:
                b=trained(arm,tag);pred[arm][val]=base[val]+data[arm][val]*b
        if not (seen==1).all():raise ValueError('OOF 미포괄')
        split={}
        for subset,mask in [('all',np.ones(len(y),bool)),('exposed',exposed)]:
            split[subset]={k:metrics(y[mask],score[mask]) for k,score in dict(S=base,**pred).items()}
        split['family_ci']=family_ci(y,base,pred['aligned'],groups)
        s,m,a=(split['all'][k] for k in ('S','mean','aligned'))
        decisions[rep]=dict(improve_all_three=all(x<z for x,z in zip(a['mae'],s['mae'])),
            preserve_both_strict=all(x>=z for x,z in zip(a['hits'],s['hits'])),
            preserve_upper=all(x>=z for x,z in zip(a['upper_hits'],s['upper_hits'])),
            beat_mean=np.mean(np.array(a['mae'])/s['mae'])<np.mean(np.array(m['mae'])/s['mae']))
        decisions[rep]={k:bool(v) for k,v in decisions[rep].items()}
        result[rep]=split
        np.savez(out/(rep+'-oof.npz'),md5=keys,family=groups,base=base,**pred)
    final={a:trained(a,'final') for a in ARMS}
    passed=all(all(r.values()) for r in decisions.values())
    report=dict(signatures=signature,boundary=json.loads((out/'boundary.json').read_bytes()),
                charts_with_tempo_or_scroll_change=sum(int(r['changes'])>0 for r in features),
                charts_with_exposure=int(exposed.sum()),repeat_groups=2,outer_folds=4,settings=2,
                inner_S_R_BEST_bundles=nm['nested_refits'],masked_BEST_rows=nm['best_rows'],outer_axis_fits=32,
                final_axis_fits=4,physical_coefficients=final,results=result,decision=decisions,passed=passed)
    write_json(out/'decision.json',report)
    write_json(out/'freeze.json',dict(protocol=signature['protocol'],artifact=sha(out/'decision.json'),
        coefficients=final['aligned'],fitted_md5_sha256=hashlib.sha256(keys.tobytes()).hexdigest(),eligible=passed))
    print(json.dumps({k:report[k] for k in ('physical_coefficients','decision','passed')}))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('private',type=Path)
    os.umask(0o077)
    run(parser.parse_args().private.resolve())
