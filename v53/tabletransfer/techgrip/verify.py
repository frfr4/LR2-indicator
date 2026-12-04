"""원곡군 연결, 평가 격리, TECH 표식과 동결 가격의 최적조건을 독립 검산한다."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/'fingering'))
from radar_s import panels, trainset

AXES = ('notes', 'tech', 'delay', 'jack', 'chord', 'stamina', 'scratch', 'soflan')


def table(path, sep='\t'):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f, delimiter=sep))


def graph_families(rows, old_keys, old_families):
    keys = sorted(r['md5'] for r in rows)
    index = {k: i for i,k in enumerate(keys)}
    assert len(keys) == len(index)
    edges = []
    for groups in ([(r['md5'], r['family']) for r in rows], zip(old_keys, old_families, strict=True)):
        first = {}
        for md, group in groups:
            i = index[md]
            edges.append((i, first.setdefault(group,i)))
    u,v = np.asarray(edges).T
    graph = coo_matrix((np.ones(len(u), dtype=bool),(u,v)), shape=(len(keys),len(keys)))
    _, component = connected_components(graph, directed=False)
    representative = {}
    return {k: representative.setdefault(c,k) for k,c in zip(keys,component,strict=True)}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def family_weights(groups):
    counts = Counter(groups)
    return np.array([1/counts[g] for g in groups])


def verify(private, run):
    os.chdir(private/'repro/run')
    with np.load('s_inputs.npz') as data:
        study, ids, solo, old_dev, target = trainset(data)
        md, gauge_dev = data['md'], data['dev']
    connected = graph_families(table(private/'tabletransfer/splits.tsv'), study.keys, study.c.family)
    families = np.array([connected[k] for k in md])
    all_families = np.array([connected[k] for k in study.keys])
    blind = {r['MD5'] for r in table(HERE.parent/'blind30/v53s.csv',',')}
    arm, mentions = panels(study)
    historical = study.p.any(1) | study.s.any(1)
    held = np.isfinite(target) & ~old_dev
    blind_families = {connected[k] for k in blind}
    protected = set(all_families[arm | historical | study.tags.any(1)]) | set(families[held]) | blind_families
    hard = study.hard[ids]
    blocked = np.isin(families,list(protected))
    train = gauge_dev & (study.c.split[ids]=='development') & np.isfinite(hard) & ~blocked
    native_path = private/'tabletransfer/native.tsv'
    native = {r['md5']:r for r in table(native_path)}
    base = np.array([[float(native[k]['axis_'+axis]) for axis in AXES] for k in md])
    weak = train & (base.argmax(1)==1)
    split = table(run/'splits.tsv')
    assert [r['md5'] for r in split] == list(md)
    assert [r['family'] for r in split] == list(families)
    fold = np.array([int(hashlib.sha256(('techgrip-v1/'+g).encode()).hexdigest()[:8],16)%5 for g in families])
    assert np.array_equal(fold,[int(r['fold']) for r in split])
    assert np.array_equal(base,[[float(r[f's{i}']) for i in range(8)] for r in split])
    masks = dict(train=train, weak_tech=weak, held=held, special=solo[ids], arm=arm[ids],
                 user=historical[ids], blind30=np.isin(md,list(blind)), blocked=blocked,
                 blind30_family=np.isin(families,list(blind_families)))
    for name, mask in masks.items():
        assert np.array_equal(mask,[r[name]=='1' for r in split])
    assert not set(families[train]) & protected
    frozen = json.loads((run/'frozen.json').read_bytes())
    for name, expected in frozen['input_sha256'].items():
        path = run/name if name.endswith('.tsv') else HERE/name
        assert digest(path)==expected
    work_by_md = {r['md5']:float(r['work']) for r in table(run/'features.tsv')}
    work = np.array([work_by_md[k] for k in md])
    assert np.isfinite(work).all() and min(work)>=0.
    status = Counter()
    assert set(frozen['models'])=={'0','1','2','3','4','final'}
    oof = np.full(len(md),np.nan)
    proxy = np.full(len(md),np.nan)
    for tag, model in frozen['models'].items():
        use = train if tag=='final' else train & (fold!=int(tag))
        assert tag=='final' or not set(families[use]) & set(families[train & ~use])
        scale = use & (hard>=3) & (hard<=26)
        active = use & weak
        assert model['n_scale']==int(scale.sum()) and set(model['fit_md5'])==set(md[active])
        design = np.column_stack((np.ones(scale.sum()),hard[scale]))
        residual = design@model['scale'] - base[scale].max(1)
        gradient = design.T@(family_weights(families[scale])*residual/np.hypot(1.,residual/38))
        assert np.max(abs(gradient))/scale.sum()<1e-8
        p = model['price']
        err = base[active,1] + p*work[active] - (model['scale'][0]+model['scale'][1]*hard[active])
        slope = float(np.sum(family_weights(families[active])*work[active]*err/np.hypot(1.,err/38)))
        assert p>=0 and (abs(slope)<1e-7 if p>0 else slope>=-1e-7)
        status[model['price_status']]+=1
        if tag!='final':
            valid = train & ~use
            oof[valid] = base[valid,1] + p*work[valid]
            proxy[valid] = model['scale'][0] + model['scale'][1]*hard[valid]
    final_price = frozen['models']['final']['price']
    pred = table(run/'predictions.tsv')
    assert [r['md5'] for r in pred]==list(md)
    for key, values in [('s_tech',base[:,1]),('candidate_tech',base[:,1]+final_price*work),
                        ('oof_tech',oof),('oof_target',proxy)]:
        np.testing.assert_allclose([float(r[key]) for r in pred],values,rtol=0,atol=1e-9,equal_nan=True)
    blind_pred = table(run/'blind30.tsv')
    assert len(blind_pred)==len(blind)==30 and {r['md5'] for r in blind_pred}==blind
    blind_axes = ('NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOF-LAN')
    changed = 0
    for r in blind_pred:
        for name, source in zip(blind_axes,AXES,strict=True):
            native_score = float(native[r['md5']]['axis_'+source])
            expected = native_score + (final_price*work_by_md[r['md5']] if name=='TECH' else 0.)
            assert r[name]==f'{expected:.2f}'
            changed += r[name]!=f'{native_score:.2f}'
    report = json.loads((run/'result.json').read_bytes())
    for key, scores in [('S',base[:,1]),('candidate',base[:,1]+final_price*work)]:
        candidate = base.copy()
        candidate[:,1] = scores
        errors = abs(candidate.max(1)-target)[held]
        metrics = report['metrics'][key]['old_428']
        assert metrics['n']==len(errors)==428
        np.testing.assert_allclose([metrics[k] for k in ('mae','median','p90','worst')],
                                   [errors.mean(),np.median(errors),np.quantile(errors,.9),max(errors)],
                                   rtol=0,atol=1e-9)
    flags = {'user_primary':study.p[ids,1], 'user_secondary':study.s[ids,1],
             'specialist':study.tags[ids,1], 'community_mention':mentions[ids,1]}
    counts = {}
    for name in ('train','weak_tech','held','special','arm','user','blind30_family'):
        mask = masks[name]
        counts[name] = {'charts':int(mask.sum()),'families':len(set(families[mask])),
                        'explicit_tech':{k:int((mask&v).sum()) for k,v in flags.items()}}
    return {'native_sha256':digest(native_path), 'split_sha256':digest(run/'splits.tsv'),
            'frozen_sha256':digest(run/'frozen.json'), 'blind_families':len(blind_families),
            'historical_family_overlap_with_train':len(set(families[train])&protected),
            'predictions_checked':len(pred), 'blind_axis_cells_checked':len(blind_pred)*8,
            'blind_axis_cells_changed':changed,
            'price_status_including_full_fit':dict(status), 'panels':counts}


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('private_root',type=Path)
    p.add_argument('run',type=Path)
    args = p.parse_args()
    print(json.dumps(verify(args.private_root.resolve(),args.run.resolve()),indent=2))
