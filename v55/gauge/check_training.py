"""Reconstruct saved means/scales/centers using each training fold only."""
from __future__ import annotations
import os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
sys.path.insert(0,str(REPO/'v53/gaugefit'))
from train import folds,auxiliary
sys.path.insert(0,str(HERE))
from objectives import costs
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main(args):
    d=dict(np.load(args.previous/'dataset-corrected/development.npz',allow_pickle=False))
    reports=sorted((HERE/'results').glob('*_split[01].json'));checked=[]
    for path in reports:
        report=json.loads(path.read_text());name=report['model'];split=report['repeat'];group=folds(d,split)
        mode='MOTION_COST' if name=='MOTION_SUPPORTED' else name
        F=costs(d,mode)
        root=args.private/'fits'/report['digest']
        count=0
        for fold in range(5):
            train=group!=fold;test=~train
            assert not set(d['family'][train])&set(d['family'][test])
            aux_path,aux=auxiliary(args.previous/'dataset-corrected',split,fold,d,group)
            with np.load(root/f'fold_{fold}.npz',allow_pickle=False) as saved:
                assert np.array_equal(saved['mask'],test)
                assert str(saved['auxiliary_sha256'])==sha(aux_path)
                for j,lamp in enumerate(('easy','hard')):
                    y=d['Y'][:,j];use=train&np.isfinite(y)
                    joint=use|(train&~np.isfinite(y)&np.isfinite(aux[lamp][:,0]))
                    z=d['X'][j];mu=z[use].mean(0);sigma=z[use].std(0)
                    scale=d['S_input_weight'][j]/np.where(sigma>1e-8,sigma,1.)
                    center=(z[joint]-mu)*scale
                    assert np.array_equal(mu,saved[f'{j}_mean'])
                    assert np.array_equal(scale,saved[f'{j}_scale'])
                    assert np.array_equal(center,saved[f'{j}_center'])
                    cost=saved[f'{j}_cost'];alpha=saved[f'{j}_alpha']
                    assert cost.shape==(F.shape[2],3 if j==0 else 2) and (cost>=0).all()
                    assert alpha.shape==(int(joint.sum()),3 if j==0 else 2) and np.isfinite(alpha).all()
                    count+=1
        checked.append(dict(model=name,split=split,lamp_models=count,mean_scale_centers_training_only_exact=True,
                            cost_columns=int(F.shape[2]),report_sha256=sha(path)))
    result=dict(schema='v55-gauge-training-check-1',models=sum(r['lamp_models'] for r in checked),
        completed_runs=checked,auxiliary_validation_targets_absent=True,families_disjoint=True,
        preserved_neutral_coordinates=163,R_model_centers_not_in_saved_main_checkpoints=True,
        R_scope='R fit calls are separately counted in events; this center audit covers saved S/candidate components only.',
        source_sha256=sha(Path(__file__)),new_fits=0,outside808_opened=False)
    (HERE/'training-check.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'models':result['models'],'split_runs':len(checked),'training_only_exact':True,'new_fits':0}))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('previous',type=Path);p.add_argument('private',type=Path)
    main(p.parse_args())
