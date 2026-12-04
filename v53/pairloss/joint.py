"""손 처리량과 게이지별 시간 분포를 사용해 S의 공통 오차와 격차 오차를 함께 학습한다."""
import argparse
import csv
import fcntl
import hashlib
import itertools
import json
import os
from pathlib import Path

import numpy as np
import scipy
from scipy.linalg import solve

from evidence import sha
from residual import baseline
from train import HERE, atomic, explicit_splits, metrics, native_base, save_json

# 뷰, 기준 정규화, 격차/공통 정규화의 비, 강건 손실의 기준 잔차.
GRID = list(itertools.product(range(4), (.02, .12, .72, 4.32, 25.92), (.2, 1., 5.), (.4, 1., 2.5)))


def banks(hand):
    # 키보드/비트콘을 각 차분의 두 관측 조건으로 요약한다.
    # 평균과 시간순 접미부의 차이, 8제곱평균과 4제곱평균의 차이에는 부호가 있다.
    load = np.log1p(hand[..., 1:])
    mean = load.mean((1, 2))
    body = mean[:, 1]
    suffix = mean[:, 5] - mean[:, 1]
    peak = mean[:, 2] - mean[:, 1]
    devices = load[:, :, 1].mean(1) - load[:, :, 0].mean(1)
    layouts = (load.max(1) - load.min(1)).mean(1)
    def make(columns):
        return np.column_stack(columns)
    return [
        make([body, suffix, peak]),
        make([body, suffix, peak, devices[:, 1], devices[:, 5], layouts[:, 2]]),
        make([mean[:, 0], body, suffix, peak, mean[:, 4]-mean[:, 0], layouts[:, 1], layouts[:, 5]]),
        make([body, suffix, peak, body*suffix, body*peak, devices[:, 1], devices[:, 5], layouts[:, 2]]),
    ]


def fit(raw, family, truth, base, train, ridge, relative_ridge, cutoff):
    mask = train & np.isfinite(truth).all(axis=1)
    residual = truth[mask] - base[mask]
    targets = np.column_stack((residual.mean(1), (residual[:, 1]-residual[:, 0])/2))
    _, index, size = np.unique(family[mask], return_inverse=True, return_counts=True)
    weight = 1./size[index]
    weight /= weight.sum()
    center = np.average(raw[mask], axis=0, weights=weight)
    scale = np.sqrt(np.average((raw[mask]-center)**2, axis=0, weights=weight))
    normalized = (raw-center) / np.where(scale>1e-8, scale, 1.)
    X = np.column_stack((np.ones(len(raw)), normalized))
    x = X[mask]
    identity = np.eye(x.shape[1])
    coef = np.zeros((x.shape[1],2))
    # 공통/격차의 2차원 잔차 길이에 Huber 가중치를 준다. 출력은 자유로운 선형식이다.
    for _ in range(8):
        length = np.linalg.norm(targets-x @ coef, axis=1)
        w = weight*np.minimum(1., cutoff/np.maximum(length,1e-12))
        gram = x.T @ (w[:,None]*x)
        rhs = x.T @ (w[:,None]*targets)
        coef = np.column_stack([solve(gram+penalty*identity, rhs[:,i], assume_a='pos')
                                for i,penalty in enumerate((ridge, ridge*relative_ridge))])
    components = X @ coef
    delta = np.column_stack((components[:,0]-components[:,1], components[:,0]+components[:,1]))
    return delta, (center, scale, coef)


def gate(old, new):
    return (all(c['mae'] < p['mae'] for p,c in zip(old,new))
            and all(c['p90'] <= p['p90'] and c['strict'] >= p['strict'] for p,c in zip(old[:2],new[:2])))


def read_data(prepared):
    with np.load(prepared/'s_inputs.npz',allow_pickle=False) as f:
        d = {k:f[k] for k in ('dev','fold','family','md','hand','Y')}
    keep = d['dev'] & (d['fold'] != 4)
    d['Y'][~keep] = np.nan
    return d, keep


def run(prepared, nested, scratch):
    if scratch.is_relative_to(HERE.parents[1]):
        raise ValueError('비공개 중단점은 저장소 밖에 둡니다.')
    paths = [Path(__file__), HERE/'residual.py', HERE/'train.py', HERE/'evidence.py',
             prepared/'s_inputs.npz', prepared/'native_s.tsv', nested/'manifest.json', *sorted(nested.glob('*.npz'))]
    fingerprints = {p.name:sha(p) for p in paths}
    fingerprints.update(numpy=np.__version__, scipy=scipy.__version__)
    signature = hashlib.sha256(json.dumps(fingerprints,sort_keys=True).encode()).hexdigest()
    work = scratch/signature
    work.mkdir(mode=0o700,exist_ok=True,parents=True)
    lock = (work/'lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
    save_json(work/'inputs.json', fingerprints)
    d, keep = read_data(prepared)
    views = banks(d['hand'])
    splits = list(explicit_splits(d))[:8]
    anchors = []
    predictions = []
    for name, tr, va in splits:
        base = baseline(nested,name,tr,va)
        anchors.append((va,base[va]))
        parts = []
        for view, raw in enumerate(views):
            path = work/f'{name}-{view}.npz'
            if not path.exists():
                values = []
                for v,ridge,rel,cutoff in GRID:
                    if v == view:
                        delta,_ = fit(raw, d['family'], d['Y'], base, tr, ridge,rel,cutoff)
                        values.append(base[va]+delta[va])
                atomic(path,lambda out:np.savez_compressed(out,predictions=values))
            with np.load(path,allow_pickle=False) as f:
                parts.extend(f['predictions'])
        hashed = {hashlib.sha256(arr.tobytes()).digest() for arr in parts}
        if len(hashed)!=len(GRID):
            raise ValueError('중복 동작 모델 예측')
        predictions.append(parts)
        print(name, flush=True)
    results = []
    baselines = []
    for start in (0,4):
        target = np.vstack([d['Y'][va] for va,_ in anchors[start:start+4]])
        base = np.vstack([p for _,p in anchors[start:start+4]])
        baselines.append(metrics(target,base))
        results.append([metrics(target,np.vstack([p[k] for p in predictions[start:start+4]])) for k in range(len(GRID))])
    eligible = [k for k in range(len(GRID)) if all(gate(b,rows[k]) for b,rows in zip(baselines,results))]
    def score(k):
        return max(sum(c['mae']-p['mae'] for c,p in zip(rows[k],b)) for rows,b in zip(results,baselines))
    chosen = min(eligible or range(len(GRID)), key=lambda k:(score(k),k))
    with (work/'search.tsv').open('w') as f:
        wr = csv.writer(f,delimiter='\t',lineterminator='\n')
        wr.writerow(['id','view','regularization','contrast_multiplier','huber', 'partition','easy','hard','gap','easy_p90','hard_p90','easy_hits','hard_hits','passed'])
        for k,params in enumerate(GRID):
            for split,(rows,b) in enumerate(zip(results,baselines)):
                row = rows[k]
                wr.writerow([k,*params,split,*[r['mae'] for r in row],*[r['p90'] for r in row[:2]],
                             *[r['strict'] for r in row[:2]],int(gate(b,row))])
    result = dict(settings=len(GRID),fold_fits=8*len(GRID),fingerprint=signature,selected=chosen,
                  parameters=GRID[chosen],eligible=len(eligible),passed=bool(eligible),
                  baseline=baselines,candidate=[rows[chosen] for rows in results])
    if eligible:
        base=baseline(nested,'final',keep,np.zeros_like(keep))
        v,ridge,rel,cutoff=GRID[chosen]
        adjustment, weights=fit(views[v], d['family'], d['Y'], base, keep, ridge,rel,cutoff)
        atomic(work/'weights.npz',lambda f:np.savez(f,center=weights[0],scale=weights[1],coef=weights[2]))
        pred=native_base(prepared,d['md'])+adjustment
        with (work/'predictions.tsv').open('w') as f:
            wr=csv.writer(f,delimiter='\t',lineterminator='\n')
            wr.writerow(['md5','candidate_easy','candidate_hard'])
            wr.writerows((md,*p) for md,p in zip(d['md'],pred))
        result['predictions_sha256']=sha(work/'predictions.tsv')
    save_json(work/'result.json',result)
    print(work,len(eligible),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for label in ('prepared','nested','scratch'):
        parser.add_argument(label,type=Path)
    args=parser.parse_args()
    os.umask(0o077)
    run(args.prepared.resolve(),args.nested.resolve(),args.scratch.resolve())
