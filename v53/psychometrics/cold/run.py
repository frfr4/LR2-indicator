"""고정 S 점수의 새 곡에서 motif로 예측한 개인차 기울기의 확률 예측력을 측정한다."""
import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys

for env in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[env] = '1'

import numpy as np
import scipy
from scipy.linalg import solve
from scipy.special import expit
import sklearn

HERE = Path(__file__).resolve().parent
V53 = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
from study import atomic, curve, digest, placebo, profiles
from training import latent
contrast_spec = importlib.util.spec_from_file_location("psychometric_contrasts", HERE.parent/"contrasts.py")
contrast_module = importlib.util.module_from_spec(contrast_spec)
contrast_spec.loader.exec_module(contrast_module)
interval = contrast_module.interval
sys.path.insert(0, str(V53/'identifiability/motifs'))
from features import load_features

MODELS = ('scalar','motif','shuffled')
LOSSES = ('brier','logloss')
SIGNATURE = '2268d339dbbc0972f6c9fffbbfccafc25ae27a1da704732882c861722c847d20'


def response_slopes(z, theta, difficulty, y):
    x = np.column_stack((np.ones(len(z)), z))
    offset = 3.0*(theta-difficulty)
    penalty = np.array([.5,4.,4.])
    beta = np.zeros(3)
    for _ in range(64):
        eta = offset + x@beta
        p = expit(eta)
        gradient = x.T@(p-y) + penalty*beta
        gram = x.T@((p*(1-p))[:,None]*x) + np.diag(penalty)
        step = np.linalg.solve(gram,gradient)
        if np.abs(step).max() < 1e-8:
            return beta[1:]
        old = np.logaddexp(0.,(1-2*y)*eta).sum() + .5*np.dot(penalty,beta**2)
        for power in range(25):
            candidate = beta - step/(2**power)
            new = np.logaddexp(0.,(1-2*y)*(offset+x@candidate)).sum() + .5*np.dot(penalty,candidate**2)
            if new <= old+1e-9:
                beta = candidate
                break
        else:
            raise RuntimeError('개인차 기울기 적합의 이동폭 결정 실패')
    raise RuntimeError('개인차 기울기 적합 미수렴')


def motif_ridge(x, y, family, query):
    _, idx, n = np.unique(family, return_inverse=True, return_counts=True)
    w = 1./n[idx]
    w /= w.sum()
    origin = w@x
    sd = np.sqrt(w@((x-origin)**2))
    scale = np.where(sd > 1e-12,sd,1.)
    def transform(a):
        return np.column_stack((np.ones(len(a)), (a-origin)/scale))
    a = transform(x)
    coeff = solve(a.T@(w[:,None]*a) + .5*np.eye(a.shape[1]), a.T@(w[:,None]*y), assume_a='pos')
    return transform(query)@coeff


def score(users, levels, loading, theta, real, shuffled, held_y):
    offset = 3.*(theta[users] - levels)
    eta = np.column_stack((offset, offset+real[users]@loading, offset+shuffled[users]@loading))
    prob = expit(eta)
    near = (prob[:,0]>=.25) & (prob[:,0]<=.75)
    losses = np.stack(((prob-held_y[:,None])**2, np.logaddexp(0.,(1-2.*held_y[:,None])*eta)),axis=2)
    return [[len(group), losses[group].sum(axis=0).tolist()] for group in (np.arange(len(users)), np.flatnonzero(near))]


def one_panel(d, gauge, name, panel, refs, s, x, records, y, theta, counts, slope, difficulty, anchors, calibrate, val):
    u,i,order,offsets = records
    donors = np.random.default_rng(61204).integers(2,size=len(theta)) == panel
    z = profiles(u,i,y,theta,counts,slope,difficulty,anchors,donors)
    control = placebo(z,theta,counts,donors)
    chart_ids, slopes = [], []
    for k in np.flatnonzero(calibrate):
        r = order[offsets[k]:offsets[k+1]]
        r = r[(counts[u[r]]>=8)&donors[u[r]]]
        yy = y[r]
        if len(r)<60 or min(yy.sum(), (~yy).sum())<6:
            continue
        chart_ids.append(k)
        slopes.append(response_slopes(z[u[r]],theta[u[r]],refs[d['md'][k]]['clearDifficulty'][name],yy.astype(float)))
    ids = np.array(chart_ids)
    targets = np.flatnonzero(val)
    predicted = motif_ridge(x[ids], np.array(slopes), d['family'][ids], x[targets])
    difficulty_oof = latent(s[:,gauge],d['m'])
    # 타깃용 기울기·지력·점난도는 이 지점에서 모두 확정된다.
    scored = []
    for k, coef in zip(targets, predicted):
        r = order[offsets[k]:offsets[k+1]]
        r = r[(counts[u[r]]>=8)&(~donors[u[r]])]
        if len(r):
            scored.append([int(k),score(u[r],difficulty_oof[k],coef,theta,z,control,y[r])])
    return dict(anchors=int(anchors.sum()), train_charts=len(ids), train_families=len(set(d['family'][ids])),
                slope_fits=len(ids), motif_fits=1, target_charts=len(targets), scored=scored)


def summarize(data, families):
    result = {}
    for sub,group in enumerate(('all','near')):
        rows = [(k,v[sub]) for k,v in data if v[sub][0]>0]
        ids = [k for k,_ in rows]
        if len(set(ids))!=len(rows):
            raise ValueError('같은 차분의 외부 예측이 중복되었습니다')
        fam = families[ids]
        count = np.array([v[0] for _,v in rows])
        sums = np.array([v[1] for _,v in rows])
        models = {}
        for j,m in enumerate(MODELS):
            models[m] = {loss:float(sums[:,j,t].sum()/count.sum()) for t,loss in enumerate(LOSSES)}
            models[m].update({'chart_'+loss:float(np.mean(sums[:,j,t]/count)) for t,loss in enumerate(LOSSES)})
        contrasts = {}
        for j in (0,2):
            pair = {}
            for t,loss in enumerate(LOSSES):
                delta = sums[:,1,t]-sums[:,j,t]
                pair[loss] = dict(delta=float(delta.sum()/count.sum()), family95=interval(delta,count,fam,61204),
                                  chart_delta=float(np.mean(delta/count)),
                                  chart_family95=interval(delta/count,np.ones(len(count)),fam,61204))
            contrasts[MODELS[j]]=pair
        result[group] = dict(charts=len(rows), families=len(set(fam)), n=int(count.sum()), models=models, against=contrasts)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for field in ('prepared','nested','motif_cache','private','output'):
        ap.add_argument(field,type=Path)
    args = ap.parse_args()
    prep,nested,motifs,private,output = [getattr(args,k).resolve() for k in ('prepared','nested','motif_cache','private','output')]
    if any(p.is_relative_to(V53.parent) for p in (private,motifs)):
        raise ValueError('개인 자료와 캐시는 비공개 경로에 둡니다')
    os.chdir(prep)
    ids, raw, key = load_features(prep/'clocks', motifs)
    with np.load('s_inputs.npz',allow_pickle=False) as f:
        keep = f['dev'] & (f['fold']!=4)
        if not np.array_equal(f['md'],ids) or keep.sum()!=1640:
            raise ValueError('고정 입력 행 차이')
        d = {k:f[k][keep] for k in ('md','family','fold')}
        d['m'] = f['m']
    x = raw[keep,0,:]
    if x.shape != (1640,261):
        raise ValueError('고정 원시 시계 특징 크기 불일치')
    manifest = json.loads((nested/'manifest.json').read_text())
    prov = nested.parent/'provenance.json'
    if digest(prov)!=SIGNATURE or manifest['signature']!=SIGNATURE:
        raise ValueError('기준 중첩 S의 출처 불일치')
    inputs = {name:digest(prep/name) for name in ('s_inputs.npz','observations.zip','entries.json')}
    if inputs != json.loads(prov.read_text())['inputs']:
        raise ValueError('측정 입력 지문 불일치')
    sources = [HERE/'run.py', HERE/'protocol.md', HERE.parent/'study.py', HERE.parent/'contrasts.py',
               V53/'fingering/players_fit.py', V53/'identifiability/motifs/features.py']
    ident = dict(motif=key, data=inputs, sources={str(p.relative_to(V53)):digest(p) for p in sources},
                 folds={t:manifest['splits'][t]['sha256'] for t in [f'select{f}' for f in range(4)]},
                 numpy=np.__version__, scipy=scipy.__version__, sklearn=sklearn.__version__)
    stamp = hashlib.sha256(json.dumps(ident,sort_keys=True).encode()).hexdigest()
    stage = private/stamp
    stage.mkdir(parents=True,exist_ok=True,mode=0o700)
    lock = (stage/'lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX)
    atomic(stage/'identity.json',ident)
    u,i,lamp = curve.joined(d)
    order = np.argsort(i,kind='stable')
    offsets = np.r_[0, np.cumsum(np.bincount(i,minlength=len(x)))]
    refs = curve.official_entries(prep/'entries.json')
    reserve = np.array([int(hashlib.sha256(('cold-profile/'+g).encode()).hexdigest(),16)%3==0 for g in d['family']])
    report = dict(signature=stamp, charts=len(x), families=len(set(d['family'])), historical_external_charts=0,
                  differing_game_star_predictions=0, new_hypotheses=1, fold_panels={}, results={})
    for gauge,name in enumerate(('easy','hard')):
        y = lamp >= 2+2*gauge
        accum = [[],[]]
        for fold in range(4):
            tag = f'select{fold}'
            file = nested/(tag+'.npz')
            if digest(file)!=ident['folds'][tag]:
                raise ValueError('기준 S 분할 파일 SHA 불일치')
            with np.load(file,allow_pickle=False) as base:
                val = base['val'][keep]
                tr = base['train'][keep]
                if not np.array_equal(val,d['fold']==fold) or not np.array_equal(tr,~val):
                    raise ValueError('보류 범위 불일치')
                s = base['base'][keep].copy()
                s[~val] = np.nan
            available = np.zeros(len(x),bool)
            for k in np.flatnonzero(tr):
                row = refs.get(d['md'][k],{})
                v = row.get('clearDifficulty',{}).get(name)
                available[k] = v is not None and np.isfinite(v)
            anchors,calibrate = tr & available & ~reserve, tr & available & reserve
            sets = [set(d['family'][v]) for v in (anchors,calibrate,val)]
            if any(sets[a]&sets[b] for a,b in ((0,1),(0,2),(1,2))):
                raise ValueError('선수 측정, 기울기 학습 또는 평가 간 원곡군 중복')
            slope = np.zeros(len(x))
            difficulty = np.zeros(len(x))
            for k in np.flatnonzero(anchors):
                ref = refs[d['md'][k]]
                slope[k],difficulty[k] = ref['chartDiscrimination'],ref['clearDifficulty'][name]
            todo = [p for p in (0,1) if not (stage/f'{name}-{fold}-{p}.json').exists()]
            if todo:
                theta,counts = curve.ability(u,i,y,slope,difficulty,anchors)
            for panel in (0,1):
                dest = stage/f'{name}-{fold}-{panel}.json'
                if panel in todo:
                    item = one_panel(d,gauge,name,panel,refs,s,x,(u,i,order,offsets),y,theta,counts,
                                     slope,difficulty,anchors,calibrate,val)
                    atomic(dest,item)
                item = json.loads(dest.read_text())
                accum[panel].extend(item.pop('scored'))
                report['fold_panels'][dest.stem] = item
            print(name,fold,'완료',flush=True)
        for panel in (0,1):
            report['results'][f'{name}-{panel}'] = summarize(accum[panel],d['family'])
    report['transfer_gate'] = all(a['brier']['delta']<0 and a['logloss']['delta']<0 and a['brier']['family95'][1]<0
                                  for p in report['results'].values() for a in p['all']['against'].values())
    if output.exists() and json.loads(output.read_text())!=report:
        raise ValueError('기존 집계와 다릅니다. 다른 경로를 사용하세요')
    atomic(output, report)
    print(stamp, report['transfer_gate'],flush=True)


if __name__=='__main__':
    os.umask(0o077)
    main()
