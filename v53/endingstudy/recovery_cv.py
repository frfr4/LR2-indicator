"""기본 TOTAL 대비 실제 TOTAL의 손 부담 변화량을 개발 원곡군에서만 재학습한다."""
import argparse
import hashlib
from pathlib import Path
import numpy as np

from study import BLEND, MODEL, coordinates, common, infer, learn
from training import stars


def easy_part(output, ruler):
    # HARD neutral is shared and cancels in the paired difference.
    ability, _, share = BLEND
    direct = (1-ability)*output[:,0] + ability*stars(output[:,1],ruler)
    return (1-share)*direct - share*output[:,4]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('replay',type=Path)
    cli.add_argument('base_results',type=Path)
    args = cli.parse_args()
    common.OUT = args.base_results.resolve()
    import json
    stamp = json.loads((common.OUT/'frozen.json').read_text())['input_sha256']
    base_cache = common.OUT/'checkpoints'/stamp
    revision = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    cache = base_cache/('recovery-'+revision)
    cache.mkdir(exist_ok=True)

    d = common.load()
    choices, measured = coordinates(d,args.replay)
    subset = d['dev']
    assert subset.sum() == 2027
    train_y = d['Y'].copy()
    train_y[~subset] = np.nan
    prices = d['F'][0]
    neutral = measured[:,:,:,1].mean(axis=(1,2))
    real = measured[:,:,:,2].mean(axis=(1,2))
    extra = np.log(real/neutral)
    assert np.isfinite(extra[subset]).all()
    augmented = np.column_stack((prices,extra))
    out = np.full((3,len(subset),2),np.nan)
    names = ['S','S_recovery','chronological_recovery']
    rows=[]
    for fold in range(5):
        tr = subset & (d['fold'] != fold)
        te = subset & (d['fold'] == fold)
        assert not set(d['family'][tr]) & set(d['family'][te])
        with np.load(base_cache/f'fold_{fold}.npz') as prev:
            assert np.array_equal(te,prev['mask'])
            out[0,te] = prev['values'][0]
        path = cache/f'fold_{fold}.npz'
        if path.exists():
            with np.load(path) as partial:
                out[1:,te] = partial['values']
        else:
            yy = train_y.copy()
            yy[~tr] = np.nan
            with np.load(f's_aux_{fold}.npz') as aux:
                raw = []
                for (z,w),cost in ((choices[0],prices),(choices[0],augmented),(choices[2],augmented)):
                    model = learn(z,w,cost,0,MODEL,d['pop'],yy[:,0],tr,d['m'],aux['easy'],yy[:,1])
                    est = easy_part(infer(z[te],cost[te],model,MODEL),d['m'])
                    if cost is augmented:
                        assert (model[-1][-1]>=0.).all()
                        higher = cost[te].copy()
                        higher[:,-1] += .01
                        increased = easy_part(infer(z[te],higher,model,MODEL),d['m'])
                        assert np.all(increased >= est-1.e-12)
                    raw.append(est)
                for i in (1,2):
                    out[i,te] = out[0,te]
                    out[i,te,0] += .8*(raw[i]-raw[0])
            with path.with_suffix('.part').open('wb') as f:
                np.savez(f,values=out[1:,te])
            path.with_suffix('.part').replace(path)
        for name,model in zip(names,out):
            rows.append([fold,name,*common.metric(model[te],train_y[te])])
    assert np.isnan(out[:,~subset]).all()
    for name,model in zip(names,out):
        rows.append(['all',name,*common.metric(model[subset],train_y[subset])])
    common.save('recovery_cv.tsv',['fold','model',*common.METRICS],rows)
    # Freeze the development-only model for the next set of song families.
    # No outside estimates, including the two original questions, are emitted.
    final_path = cache/'S_recovery.npz'
    if not final_path.exists():
        z,w = choices[0]
        with np.load('s_aux_-1.npz') as proxy:
            model = learn(z,w,augmented,0,MODEL,d['pop'],train_y[:,0],subset,
                          d['m'],proxy['easy'],train_y[:,1])
        with final_path.with_suffix('.part').open('wb') as f:
            np.savez(f,**dict(zip(('mean','scale','centers','alpha','price'),model)))
        final_path.with_suffix('.part').replace(final_path)
    with np.load(final_path) as model:
        assert np.all(model['price'][-1]>=0.)
        details = {'model':'S_recovery','development_only':True,'coordinates':'S',
                   'extra_cost':'log(mean(actual_capacity)/mean(default_capacity))',
                   'shape':list(model['centers'].shape),
                   'input_sha256':stamp,'recovery_script_sha256':revision,
                   'weights_sha256':hashlib.sha256(final_path.read_bytes()).hexdigest(),
                   'new_cost_coefficients':model['price'][-1].tolist()}
    common.dump(common.OUT/'frozen_recovery.json',details)

if __name__ == '__main__':
    main()
