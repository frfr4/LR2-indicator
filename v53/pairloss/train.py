"""개발 곡군의 공통 선수 쌍으로 손동작 비용을 재적합한다. 보류 자료는 선발에 쓰지 않는다."""
import argparse
import csv
import fcntl
import hashlib
import itertools
import json
import os
from pathlib import Path
import tempfile

import numpy as np
from scipy.linalg import solve

from evidence import comparison_pairs, counts, features, packed_records, physical, sha

HERE = Path(__file__).resolve().parent
SUPPORT = (35, 100, 250)
TRUST = (0., 1/3, 2/3, 1.)
RIDGE = (.0003, .001, .003, .01, .03, .1, .3, 1.)
PAIR = (.015, .04, .09, .18, .36, .72, 1.44, 2.88)
GRID = list(itertools.product(range(12), range(3), range(4), range(8), range(8)))
GRID_SIZE = len(GRID)
assert GRID_SIZE == 9216


def atomic(path, writer):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        part = Path(stream.name)
        try:
            writer(stream)
        except BaseException:
            part.unlink(missing_ok=True)
            raise
    part.replace(path)


def save_json(path, data):
    atomic(path, lambda stream: stream.write((json.dumps(data, indent=2, ensure_ascii=False,
                                                        sort_keys=True, allow_nan=False) + "\n").encode()))


def fit_context(d, x, j, train, val):
    y = d['Y'][:, j]
    mask = train & np.isfinite(y)
    family = d['family'][mask]
    _, at, n = np.unique(family, return_inverse=True, return_counts=True)
    w = 1. / n[at]
    w /= w.sum()
    center = np.average(x[mask], axis=0, weights=w)
    z = x - center
    # 같은 움직임에 붙는 게이지 비용의 합동 앵커 적합. 차분쌍은 이 비용을 변경할 수 없다.
    g = d['F'][j, :, 0]
    gc = np.average(g[mask], weights=w)
    price_x = np.column_stack((z[mask], g[mask] - gc))
    gram = price_x.T @ (w[:,None]*price_x)
    price = max(0., solve(gram + .02*np.eye(len(gram)), price_x.T @ (w*y[mask]),
                          assume_a='pos')[-1])
    neutral = y[mask] - price*g[mask]
    intercept = np.average(neutral, weights=w)
    zt = z[mask]
    return dict(x=z, truth=y[val], val=val, offset=intercept+price*g[val], gauge=price*g,
                H=zt.T @ (w[:,None]*zt), rhs=zt.T @ (w*(neutral-intercept)), absolute=y,
                price=float(price))


def paired_normal(c, edges, observations, j, support, trust):
    a, b = edges
    common, left, right = observations[:, [0, 1+2*j, 2+2*j]].T
    use = (common >= support) & (left+right >= 10)
    a, b, left, right = a[use], b[use], left[use], right[use]
    log_odds = np.log((left+.5)/(right+.5))
    precision = (left+.5)*(right+.5)/(left+right+1.)
    # 한 인기 차분이 수많은 쌍의 근거가 되는 효과를 줄인다.
    degree = np.bincount(np.r_[a,b], minlength=len(c["x"]))
    w = precision**trust / np.sqrt(degree[a]*degree[b])
    w /= w.sum()
    truth = c['absolute']
    known = np.isfinite(truth[a]) & np.isfinite(truth[b])
    # 별점 차이와 조건부 성공 로그 오즈의 눈금을 해당 훈련 원곡군 안에서만 연결한다.
    wk = w[known]
    lk = log_odds[known]
    slope = max(0., (wk*lk) @ (truth[b[known]]-truth[a[known]]) / ((wk*lk) @ lk))
    target = slope * log_odds - (c['gauge'][b] - c['gauge'][a])
    diff = c['x'][b] - c['x'][a]
    return diff.T @ (w[:,None]*diff), diff.T @ (w*target), (len(w), int(known.sum()), float(slope))


def heads(c, pair_matrix, pair_rhs, ridge, strengths):
    penalty = ridge*np.eye(len(c['rhs']))
    x = c['x'][c['val']]
    anchor = solve(c['H']+penalty, c['rhs'], assume_a='pos')
    coefs = np.stack([solve(c['H']+penalty+s*pair_matrix, c['rhs']+s*pair_rhs,
                            assume_a='pos') for s in strengths])
    return c['offset'] + x @ anchor, c['offset'][:,None] + x @ coefs.T, coefs - anchor


def explicit_splits(d):
    keep = d['dev'] & (d['fold'] != 4)
    for f in range(4):
        yield f'select{f}', keep & (d['fold'] != f), keep & (d['fold'] == f)
    hashes = np.array([int(hashlib.sha256(('pairloss-r1-'+f).encode()).hexdigest()[:8],16) % 4
                       for f in d['family']])
    for f in range(4):
        yield f'confirm{f}', keep & (hashes != f), keep & (hashes == f)
    yield 'challenge', keep, d['dev'] & ~keep
    yield 'external', d['dev'], ~d['dev']


def graph(block, d, train, physical_distance, packed):
    block.mkdir(exist_ok=True)
    path = block / 'graph.npz'
    if not path.exists():
        edges = comparison_pairs(train, physical_distance, d['family'])
        obs = counts(edges, packed)
        atomic(path, lambda out: np.savez(out, edges=edges, observations=obs))
    with np.load(path) as f:
        e, obs = f['edges'], f['observations']
    assert train[e].all() and (d['family'][e[0]] != d['family'][e[1]]).all()
    return e, obs


def round_scores(actual, prediction, anchor):
    measured = np.isfinite(actual)
    truth = np.rint(100*actual[measured])
    e = np.abs(np.rint(100*prediction[measured,:])-truth[:,None])*.01
    a = np.abs(np.rint(100*anchor[measured])-truth)*.01
    return np.c_[e.mean(0), np.quantile(e,.9,axis=0), np.repeat(a.mean(),e.shape[1]),
                 np.repeat(np.quantile(a,.9),e.shape[1])]


def run_split(block, d, train, val, packed, banks, tested):
    assert not set(d['family'][train]) & set(d['family'][val])
    assert train.sum() > 0 and val.sum() > 0
    edges, observations = graph(block, d, train, banks[0][1], packed)
    output = []
    for j in range(2):
        all_scores = np.full((GRID_SIZE,4), np.nan)
        distinct = set()
        for view in sorted(set(GRID[k][0] for k in tested[j])):
            c = fit_context(d, features(banks[j],train,view), j, train, val)
            subset = [k for k in tested[j] if GRID[k][0] == view]
            for s, t in sorted(set(GRID[k][1:3] for k in subset)):
                indices = [k for k in subset if GRID[k][1:3] == (s,t)]
                # 회차당 최대 64개의 독립 정규방정식 해와 평가 지표를 원자적으로 저장한다.
                key = hashlib.sha256(np.array(indices,dtype='<i4').tobytes()).hexdigest()[:12]
                path = block / f'g{j}-v{view}-s{s}-t{t}-{key}.npz'
                if not path.exists():
                    matrix, rhs, support = paired_normal(c, edges, observations, j, SUPPORT[s], TRUST[t])
                    scores, hashes = [], []
                    for ri in sorted(set(GRID[k][3] for k in indices)):
                        weights = [PAIR[GRID[k][4]] for k in indices if GRID[k][3] == ri]
                        anchor, preds, coefs = heads(c,matrix,rhs,RIDGE[ri],weights)
                        scores.extend(round_scores(c['truth'],preds,anchor))
                        hashes.extend(hashlib.sha256(v.tobytes()).hexdigest() for v in preds.T)
                    assert len(set(hashes)) == len(indices)
                    atomic(path, lambda out: np.savez(out, scores=scores, indices=indices, support=support, hashes=hashes))
                with np.load(path) as f:
                    assert np.array_equal(f['indices'],indices)
                    all_scores[indices] = f['scores']
                    distinct.update(f['hashes'].tolist())
        if len(distinct) != len(tested[j]):
            raise ValueError('같은 분할에서 동일한 예측을 낸 설정이 중복됐습니다.')
        output.append(all_scores)
    return np.array(output)


def order(scores, candidates):
    # 현행 S값 없이 동일 특징·동일 벌점의 앵커 대조에 대한 MAE와 p90 변화로 선발한다.
    return sorted(candidates, key=lambda i: (scores[i,0]-scores[i,2]
                                              + .15*(scores[i,1]-scores[i,3]),scores[i,0],i))


def evaluate_fixed(block, d, train, val, packed, banks, choices):
    edges, observations = graph(block,d,train,banks[0][1],packed)
    corrections, models = [], []
    for j, key in enumerate(choices):
        view, s, t, ri, pi = GRID[key]
        c = fit_context(d,features(banks[j],train,view),j,train,val)
        matrix, rhs, support = paired_normal(c,edges,observations,j,SUPPORT[s],TRUST[t])
        anchor, pred, delta = heads(c,matrix,rhs,RIDGE[ri],[PAIR[pi]])
        corrections.append(pred[:,0]-anchor)
        models.append(dict(id=key, view=view, support=SUPPORT[s], trust=TRUST[t],
                           ridge=RIDGE[ri], pair=PAIR[pi], pairs=support[0],
                           anchor_pairs=support[1], stars_per_log_odds=support[2],
                           delta_sha=hashlib.sha256(delta.tobytes()).hexdigest()))
    return np.column_stack(corrections), models


def metrics(y, prediction):
    y = np.rint(100*y)
    p = np.rint(100*prediction)
    cols = []
    for actual, pred in [(y[:,0],p[:,0]),(y[:,1],p[:,1]),(y[:,1]-y[:,0],p[:,1]-p[:,0])]:
        take = np.isfinite(actual)
        e = np.abs(actual[take]-pred[take])
        cols.append(dict(n=int(take.sum()),mae=float(e.mean()/100),p90=float(np.quantile(e,.9)/100),
                         median=float(np.median(e)/100),max=float(e.max()/100)))
        if len(cols) <= 2:
            cols[-1]['strict'] = int(((actual[take]<=2800)&(e<np.where(actual[take]<2500,30,20))).sum())
    return cols


def native_base(prepared, ids):
    path = prepared / 'native_s.tsv'
    if not np.array_equal(np.loadtxt(path, usecols=0, dtype=str), ids):
        raise ValueError("원시 S 행 식별자 불일치")
    return np.loadtxt(path,usecols=(1,2))


def run(args):
    from importlib.metadata import version
    folder, prepared, s_gate = (p.resolve() for p in [args.scratch,args.prepared,args.s_gate])
    if folder.is_relative_to(HERE.parents[1]):
        raise ValueError("개인 계산은 저장소 밖 폴더를 사용하세요")
    source = prepared / 's_inputs.npz'
    obs = prepared / 'observations.zip'
    identity = dict(data=sha(source), records=sha(obs), s_oof=sha(s_gate), numpy=version("numpy"),
                    scipy=version("scipy"), code={p.name:sha(p) for p in [Path(__file__),HERE/'evidence.py']})
    fingerprint = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    run_dir = folder / fingerprint
    run_dir.mkdir(parents=True,exist_ok=True)
    with (run_dir/'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
        save_json(run_dir/'inputs.json',identity)
        with np.load(source,allow_pickle=False) as f:
            d = {k:f[k] for k in ('md','dev','Y','family','fold','hand','sequence','Z','F')}
        d['Y'][~d['dev']] = np.nan
        challenge = d['dev'] & (d['fold']==4)
        challenge_y = d['Y'][challenge].copy()
        d['Y'][challenge] = np.nan
        assert d['dev'].sum()==2027 and not set(d['family'][d['dev']]) & set(d['family'][~d['dev']])
        packed = packed_records(d['md'],obs,d['dev'])
        banks = [physical(d,j) for j in range(2)]
        splits = list(explicit_splits(d))
        all_ids = [list(range(GRID_SIZE)),list(range(GRID_SIZE))]
        means = []
        for name,tr,va in splits[:4]:
            print(name,flush=True)
            means.append(run_split(run_dir/name,d,tr,va,packed,banks,all_ids))
        first = np.mean(means, axis=0)
        short = [sorted(order(first[j],all_ids[j])[:12]) for j in range(2)]
        replays = []
        for name,tr,va in splits[4:8]:
            print(name,flush=True)
            replays.append(run_split(run_dir/name,d,tr,va,packed,banks,short))
        confirm = np.mean(replays,axis=0)
        final = [order(.5*(first[j]+confirm[j]),short[j])[0] for j in range(2)]
        frozen = dict(ids=final, shortlist=short, settings_per_gauge=GRID_SIZE,
                      selection_fold_fits=2*GRID_SIZE*4, confirmation_fold_fits=2*12*4,
                      selection_families=int(len(set(d['family'][d['dev']&~challenge]))),
                      challenge_families=int(len(set(d['family'][challenge]))), fingerprint=fingerprint)
        save_json(run_dir/'frozen.json',frozen)
        with (run_dir/'search.tsv').open('w') as fp:
            w = csv.writer(fp,delimiter='\t',lineterminator='\n')
            w.writerow(['gauge','id','view','common_min','precision_power','ridge','pair_weight',
                        'mae','p90','anchor_mae','anchor_p90','confirm_mae','confirm_p90',
                        'confirm_anchor_mae','confirm_anchor_p90'])
            for j,gauge in enumerate(('EASY','HARD')):
                for i,(view,s,t,r,p) in enumerate(GRID):
                    w.writerow([gauge,i,view,SUPPORT[s],TRUST[t],RIDGE[r],PAIR[p],
                                *first[j,i],*[float(v) if np.isfinite(v) else '' for v in confirm[j,i]]])
        name,tr,va = splits[8]
        change,models = evaluate_fixed(run_dir/name,d,tr,va,packed,banks,final)
        with np.load(s_gate,allow_pickle=False) as f:
            assert np.array_equal(f['mask'],va)
            base = f['values'][0]
        proposed = base+change
        prior, candidate = metrics(challenge_y,base),metrics(challenge_y,proposed)
        passed = (all(n['mae']<=o['mae'] for o,n in zip(prior,candidate)) and
                  all(candidate[j]['strict']>=prior[j]['strict'] for j in range(2)) and
                  any(n['mae']<o['mae'] for o,n in zip(prior,candidate)))
        result = dict(frozen=frozen,models=models,baseline=prior,candidate=candidate,
                      gate=passed,challenge_charts=int(va.sum()),
                      selection_metric='difference in standalone MAE + 0.15*difference in p90',
                      baseline_file_sha256=sha(s_gate),
                      mean_abs_correction=np.abs(change).mean(0).tolist(),
                      signs=np.sign(change).sum(0).tolist())
        save_json(run_dir/'result.json',result)
        if passed:
            d['Y'][challenge] = challenge_y
            name,tr,va = splits[9]
            # 모든 차분 예측을 생성하되 새 쌍의 선수 기록은 개발 행에서만 사용한다.
            all_rows = np.ones(len(va),bool)
            delta,models=evaluate_fixed(run_dir/name,d,tr,all_rows,packed,banks,final)
            base=native_base(prepared,d['md'])
            dest=run_dir/'predictions.tsv'
            with dest.open('w') as f:
                w=csv.writer(f,delimiter='\t',lineterminator='\n')
                w.writerow(['md5','candidate_easy','candidate_hard'])
                w.writerows((md,*v) for md,v in zip(d['md'],base+delta))
            save_json(run_dir/'external.json', dict(gate=True,models=models,checksum=sha(dest)))
        print(json.dumps(result,ensure_ascii=False),flush=True)
        print(run_dir,flush=True)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prepared',type=Path)
    parser.add_argument('s_gate',type=Path, help='endingstudy의 검산된 fold_4.npz')
    parser.add_argument('scratch',type=Path)
    os.umask(0o077)
    run(parser.parse_args())
