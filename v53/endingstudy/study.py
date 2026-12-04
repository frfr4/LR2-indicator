"""S의 후보 선발과 분리한 종반 회복 연구. 준비된 비공개 폴더에서 실행한다."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import scipy

HERE = Path(__file__).resolve().parent
V53 = HERE.parent
sys.path.insert(0, str(V53 / 'rounds'))
import common
from evaluate_t import players, report
from unrated import evaluate as unrated
from fit_s import BLEND, MODEL
from search import Spec, design, infer, learn, predict
from decision import compare

NAMES = ('S', 'uniform', 'chronological')
QUESTIONS = ('38f7d300a2ba8c3289af529595566cc3', '093a8d66b89944db9e42aa2321b4f637')


def coordinates(d, replay):
    ids = np.loadtxt(replay, usecols=0, dtype=str)
    assert np.array_equal(ids, d['md'])
    x = np.loadtxt(replay, usecols=range(1, 37)).reshape(-1,6,2,3)
    assert np.all(np.isfinite(x[:,:,:,:2])) and (x[:,:,:,:2] > 0).all()
    base, weight = design(d, 0, MODEL)
    choices = [(base, weight)]
    for idx in (0, 1):
        cap = x[:,:,:,idx]
        extra = np.c_[np.log1p(cap.mean(axis=1)), np.std(cap, axis=1) / (1+cap.mean(axis=1))]
        choices.append((np.c_[base, extra], np.r_[weight, np.full(4, .35/2)]))
    return choices, x


def signature(replay, native):
    # All imported legacy code comes from the v53 tree, run from a clean checkout.
    paths = [replay, native, HERE/'study.py', HERE/'replay.cpp', HERE/'ending.hpp', Path('s_inputs.npz')]
    paths.extend(Path(f's_aux_{i}.npz') for i in range(-1,5))
    h = hashlib.sha256()
    for path in paths:
        h.update(path.name.encode())
        h.update(path.read_bytes())
    for folder in ('balance','fingering','rounds','tempo','research','cadence'):
        tree = subprocess.check_output(['git','rev-parse',f'HEAD:v53/{folder}'],cwd=V53)
        h.update(tree)
    h.update((np.__version__+' '+scipy.__version__).encode())
    return h.hexdigest()


def fit_fold(d, choices, fold, native):
    train = d['dev'] & (d['fold'] != fold)
    test = (d['dev'] & (d['fold'] == fold)) if fold >= 0 else ~d['dev']
    assert not set(d['family'][train]) & set(d['family'][test])
    yy = d['Y'].copy()
    yy[~train] = np.nan
    def raw(j, coords, proxies, spec=MODEL):
        z, w = coords
        model = learn(z, w, d['F'][j], j, spec, d['pop'], yy[:,j], train,
                      d['m'], proxies, yy[:,1] if j == 0 else None)
        return infer(z[test], d['F'][j,test], model, spec)
    with np.load(f's_aux_{fold}.npz') as aux:
        hard = raw(1, design(d, 1, MODEL), aux['hard'])
        items = [predict((raw(0, coords, aux['easy']), hard), d['m'], *BLEND) for coords in choices]
        if fold >= 0:
            # Historical S used this R cross-validation path to select its 20% share.
            prior_spec = Spec('none')
            prior_raw = [raw(j, design(d,j,prior_spec), aux[name], prior_spec)
                         for j,name in enumerate(('easy','hard'))]
            prior = predict(prior_raw, d['m'], .65, .5, .5)
        else:
            prior = native[test,2:4]
    values = .8*np.array(items) + .2*prior
    values[:,d['L'][test,34]<50,0] = -1.
    return test, values


def summary(d, pred, take):
    rows = []
    for name, yy in zip(NAMES,pred):
        rows.append([name,*common.metric(yy[take],d['Y'][take])])
    return rows


def examples(d, cap, current, candidate):
    # Choose neighbours before consulting their labels or the candidate errors.
    dev = d['dev']
    avg = cap.mean((1,2))
    shape = np.c_[np.log(avg[:,0]), np.log(avg[:,1]/avg[:,0]),
                  np.log(avg[:,2]/avg[:,1])]
    complete = np.isfinite(shape).all(axis=1)
    scale = shape[dev & complete].std(axis=0)
    rows = []
    for key in QUESTIONS:
        i = np.flatnonzero(d['md'] == key).item()
        distance = np.linalg.norm((shape - shape[i])/scale,axis=1)
        possible = (~dev & complete & np.isfinite(d['Y'][:,0]) &
                    ~np.isin(d['family'],d['family'][np.isin(d['md'], QUESTIONS)]))
        seen = set()
        selected = [i]
        for j in np.argsort(np.where(possible,distance,np.inf)):
            fam = d['family'][j]
            if not possible[j] or fam in seen: continue
            seen.add(fam)
            selected.append(j)
            if len(selected) == 7: break
        for j in selected:
            rows.append([key,d['md'][j],d['titles'][j],round(distance[j],4),
                         *np.round(avg[j],4),d['Y'][j,0],current[j,0],candidate[j,0]])
    common.save('case_neighbours.tsv',
                ['anchor','md5','title','distance','uniform','chronological','actual_TOTAL',
                 'reference_easy','S_easy','chronological_easy'],rows)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('replay', type=Path)
    cli.add_argument('native', type=Path, help='fingering/replay_s.cpp 의 전체 정밀도 S 및 R 출력')
    cli.add_argument('output', type=Path, help='비공개 체크포인트와 평가 결과를 보관할 디렉터리')
    args = cli.parse_args()
    common.OUT = args.output.resolve()
    common.OUT.mkdir(parents=True,exist_ok=True)
    tag = signature(args.replay, args.native)
    cache = common.OUT/'checkpoints'/tag
    cache.mkdir(parents=True,exist_ok=True)
    d = common.load()
    assert len(d['md']) == 2835 and d['dev'].sum() == 2027
    assert not d['dev'][np.isin(d['md'], QUESTIONS)].any()
    ids = np.loadtxt(args.native,usecols=0,dtype=str)
    assert np.array_equal(ids,d['md'])
    native = np.loadtxt(args.native,usecols=(1,2,3,4))
    choices, cap = coordinates(d,args.replay)
    predictions = np.full((3,len(d['md']),2),np.nan)
    for fold in [0,1,2,3,4,-1]:
        if fold == -1:
            common.save('development.tsv',['model',*common.METRICS],summary(d,predictions,d['dev']))
            common.dump(common.OUT/'frozen.json',{'id':'chronological','input_sha256':tag,
                        'selection':'prespecified','controls':['S','uniform'],'coordinate_weight':.35})
        path = cache/f'fold_{fold}.npz'
        if path.exists():
            with np.load(path) as f: test, values = f['mask'],f['values']
        else:
            test, values = fit_fold(d,choices,fold,native)
            with path.with_suffix('.part').open('wb') as stream:
                np.savez(stream,mask=test,values=values)
            path.with_suffix('.part').replace(path)
        predictions[:,test] = values
        print('fold',fold,int(test.sum()),flush=True)

    current = common.read_table(V53/'fingering/results/charts-v53s.tsv.gz')[d['T']]
    assert np.array_equal(current[:,0],d['md'])
    current = current[:,13:11:-1].astype(float)
    outside = ~d['dev']
    pred = np.round(predictions,2)
    assert np.array_equal(pred[0,outside],current[outside]), 'S 표시값 재현 실패'
    assert np.array_equal(pred[:,outside,1],np.tile(current[outside,1],(3,1)))
    common.save('heldout.tsv',['model',*common.METRICS],summary(d,pred,outside))
    # Reuse the exact seven decision checks. Held-out information has no path
    # back into either the parameters or the prespecified model.
    new = pred[2]
    hand = d['hand'][:,:,:,1,8]
    spread = (np.ptp(hand,axis=1)/hand.mean(axis=1)).mean(axis=1)
    report(d,current,new,spread,'End',common.save)
    players(d,current,new,spread,'End',common.save)
    unrated(d,current,new,'End',common.save)
    common.dump(common.OUT/'decision.json',compare(common.OUT,'End'))
    examples(d,cap,current,new)

if __name__ == '__main__':
    main()
