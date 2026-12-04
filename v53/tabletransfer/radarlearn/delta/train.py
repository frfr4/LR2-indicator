"""외부 7키 복잡도 잔차를 원곡 분할로 적합하고 하나의 TECH 후보를 동결한다."""
import argparse
import csv
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
AXES = ['NOTES', 'TECH', 'DELAY', 'JACK', 'CHORD', 'STAMINA', 'SCRATCH', 'SOF-LAN']
NATIVE_AXES = ['axis_' + a.lower().replace('-', '') for a in AXES]
BANKS = [('pivot','separate','turn'), ('return','pivot','chord','separate'),
         ('skew','turn','separate','rate','wheel'), ('pivot','chord','effort','return','effort_layout_span')]
MOMENTS = [('mean','fourth'), ('fourth','eighth'), ('mean','peak'), ('suffix','ending')]
DEVICES = [('keyboard',), ('controller',), ('keyboard','controller')]
PENALTIES = (0.01, 0.1, 1, 10, 100)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def table(path):
    with path.open() as stream:
        return list(csv.DictReader(stream, delimiter='\t'))


def save(path, obj):
    tmp = path.with_suffix('.partial')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2) + '\n')
    tmp.replace(path)


def weights(families):
    counts = Counter(families)
    return np.array([1.0 / counts[f] for f in families])


def target(fraction, strength, train, test, families):
    w = weights(families[train])
    x = np.column_stack((np.ones(len(train)), strength[train]))
    trend = np.linalg.solve(x.T @ (w[:,None]*x), x.T @ (w*fraction[train]))
    def resid(indices):
        return fraction[indices] - trend[0] - trend[1]*strength[indices]
    return w, resid(train), resid(test)


def columns(bank, moments, devices):
    return [f'motion_{device}_{moment}_{feat}' for device in devices for moment in moments for feat in bank]


def design(raw, names, transform, paired, bank_size):
    x = raw[:,names]
    u = np.log1p(x) if transform == 'log' else np.sqrt(x)
    if paired:
        # 한 장비·같은 구절의 첫 두 비용이 함께 클 때의 부담.
        combined = np.sqrt(u[:,::bank_size] * u[:,1::bank_size])
        u = np.column_stack((u, combined))
    return np.ascontiguousarray(u)


def fit_system(design_matrix, train, w, y):
    x = design_matrix[train]
    center = np.average(x, axis=0, weights=w)
    scale = np.sqrt(np.average((x-center)**2, axis=0, weights=w))
    scale[scale == 0] = 1.0
    normal = (x-center)/scale
    intercept = np.average(y, weights=w)
    return normal.T @ (w[:,None]*normal), normal.T @ (w*(y-intercept)), center, scale, intercept


def solve(system, penalty):
    gram, rhs, center, scale, intercept = system
    coef = np.linalg.solve(gram + penalty*np.eye(len(rhs)), rhs) / scale
    bias = intercept - center@coef
    return coef, float(bias)


def raw_arrays(rows):
    names = sorted({n for b,m,d in itertools.product(BANKS,MOMENTS,DEVICES) for n in columns(b,m,d)})
    values = np.array([[float(r[n]) for n in names] for r in rows])
    assert np.isfinite(values).all() and np.min(values) >= 0
    scores = np.array([[float(r[n]) for n in NATIVE_AXES] for r in rows])
    return names, values, scores


def predict(rows, model, output):
    names, raw, scores = raw_arrays(rows)
    design_matrix = design(raw, [names.index(n) for n in model['columns']], model['transform'],
                           model['paired'], model['bank_size'])
    correction = design_matrix @ np.array(model['coefficients']) + model['bias']
    scores[:,1] *= np.exp(correction)
    assert np.isfinite(scores).all()
    with output.open('w') as out:
        print('md5', *AXES, sep='\t',file=out)
        for row, score in zip(rows, scores):
            print(row['md5'], *(format(v,'.17g') for v in score), sep='\t',file=out)


def train(private):
    root = private/'radarlearn-20261204'
    out = root/'delta'
    native = private/'tabletransfer/native.tsv'
    roles = root/'data/charts.tsv'
    source = out/'teacher.tsv'
    evidence = root/'data/select/labels.tsv'
    signature = {p.name:digest(p) for p in [roles, native, source, evidence, Path(__file__), HERE/'protocol.md']}
    run = out/'fits'/hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()
    run.mkdir(parents=True,exist_ok=True)
    save(run/'identity.json', signature)
    rows = sorted(table(native),key=lambda r:r['md5'])
    index = {r['md5']:i for i,r in enumerate(rows)}
    split = {r['md5']:r for r in table(roles)}
    families = np.array([split[r['md5']]['family'] for r in rows])
    role = np.array([split[r['md5']]['role'] for r in rows])
    fold = np.array([int(hashlib.sha256(f.encode()).hexdigest(),16)%3 for f in families])
    fraction = np.full(len(rows),np.nan)
    strength = np.full(len(rows),np.nan)
    teacher_rows = table(source)
    for teacher in teacher_rows:
        i = index[teacher['md5']]
        assert role[i] in ('train','select')
        c = float(teacher['complex'])
        other = max(float(teacher[k]) for k in ('power','rhythm','scratch','holding','gimmick'))
        if max(c,other) < 20000 and min(c,other) > 0:
            strength[i] = np.log1p(other)
            fraction[i] = np.log1p(c) - strength[i]
    t = np.flatnonzero((role=='train') & np.isfinite(strength))
    s = np.flatnonzero((role=='select') & np.isfinite(strength))
    pairs = [(t[fold[t]!=k],t[fold[t]==k]) for k in range(3)] + [(t,s)]
    splits = []
    for tr,te in pairs:
        assert set(families[tr]).isdisjoint(families[te])
        w,yt,yv = target(fraction,strength,tr,te,families)
        splits.append((tr,te,w,yt,yv,weights(families[te])))
    names, raw, scores = raw_arrays(rows)
    labels = sorted({(index[r['md5']],AXES.index(r['axis'])) for r in table(evidence)
                     if r['axis'] in AXES and r['evidence']=='positive'})
    li, la = np.array(labels).T
    assert np.all(role[li]=='select') and len(li)>0
    def preserved(tech):
        competing = scores[li].copy()
        competing[:,1] = tech
        ranks = (competing > competing[np.arange(len(li)),la,None]).sum(axis=1)
        return int(np.sum(ranks <= 1))
    reference = preserved(scores[li,1])
    experiments = []
    designs = itertools.product(BANKS,MOMENTS,DEVICES,('log','sqrt'),(False,True))
    for k,(bank,mom,dev,transform,paired) in enumerate(designs):
        checkpoint = run/f'group-{k:03}.json'
        if checkpoint.exists():
            experiments.extend(json.loads(checkpoint.read_text()))
            continue
        feature_names = columns(bank,mom,dev)
        x = design(raw,[names.index(n) for n in feature_names],transform,paired,len(bank))
        systems = [fit_system(x,tr,w,yt) for tr,te,w,yt,yv,wv in splits]
        results = []
        for h,penalty in enumerate(PENALTIES):
            err = []
            residuals = []
            for system,(_,te,_,_,yv,wv) in zip(systems,splits):
                coef,bias = solve(system,penalty)
                yhat = x[te]@coef + bias
                err.append(float(np.average(abs(yv-yhat),weights=wv)))
                residuals.append(yhat.astype('<f8').tobytes())
            good = preserved(scores[li,1]*np.exp(x[li]@coef+bias))
            results.append(dict(number=k*len(PENALTIES)+h, columns=feature_names, bank_size=len(bank),
                          transform=transform,paired=paired, penalty=penalty, coefficients=coef.tolist(),bias=bias,
                          oof=float(np.mean(err[:3])),select=err[3],positive_top2=good,
                          fingerprint=hashlib.sha256(b''.join(residuals[:3])).hexdigest()))
        save(checkpoint,results)
        experiments.extend(results)
        if (k+1)%48 == 0:print('완료 설정',len(experiments),flush=True)
    best = min(experiments,key=lambda c:(max(0,reference-c['positive_top2']), (c['oof']+c['select'])/2,c['number']))
    choose = {k:best[k] for k in ['number','columns','bank_size','transform','paired','coefficients','bias','penalty']}
    save(out/'model.json',choose)
    predict(rows,choose,out/'predictions.tsv')
    base = [float(np.average(abs(yv),weights=wv)) for _,_,_,_,yv,wv in splits]
    summary = dict(teacher_rows=len(teacher_rows),usable_train=len(t),usable_select=len(s),train_families=len(set(families[t])),
                   select_families=len(set(families[s])),configs=len(experiments),ridge_fits=len(experiments)*4,
                   oof_fingerprints=len({c['fingerprint'] for c in experiments}),select_positive_pairs=len(li),
                   allowed_count=sum(c['positive_top2']>=reference for c in experiments),selected=best['number'],
                   source_oof=float(np.mean(base[:3])),fitted_oof=best['oof'],source_select=base[3],fitted_select=best['select'],
                   source_top2=reference,fitted_top2=best['positive_top2'],inputs=signature,
                   eligibility='진단 및 공통 봉인검증 대상', model_sha256=digest(out/'model.json'),
                   predictions_sha256=digest(out/'predictions.tsv'))
    save(out/'frozen.json',summary)
    print(json.dumps(summary,ensure_ascii=False),flush=True)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('private',type=Path)
    parser.add_argument('--predict',type=Path,help='동결 모델을 적용할 새 무라벨 native TSV')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.predict:
        if not args.output:parser.error('--output 필요')
        model=json.loads((args.private/'radarlearn-20261204/delta/model.json').read_text())
        predict(table(args.predict),model,args.output)
    else:
        train(args.private)
