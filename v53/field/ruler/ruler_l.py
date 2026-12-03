"""One common increasing display function. No axis labels or chart IDs are predictors."""
import gzip
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"results"
sys.path.insert(0,str(ROOT.parent))
from cohort_l import Study, PRIMARY, OUT as L, timed
from price_k import development, LOW, HIGH

GRID=np.arange(0.,901.,100.)
PARAMETERS=(100,20,300)


def load(d):
    with gzip.open(L/"charts-v53l.tsv.gz","rt") as f:
        rows=f.readlines()
    assert [r.split()[0] for r in rows]==d.keys
    return rows,np.array([r.split()[1:9] for r in rows],float)


def fit(x,target,step=100,penalty=20,cut=300):
    grid=np.arange(0.,901.,step)
    # Piecewise linear residual, anchored at zero. Robust ridge regression.
    design=np.stack([np.interp(x,grid,row) for row in np.eye(len(grid))[1:]],axis=1)
    residual=target-x
    w=np.ones(len(x))
    for _ in range(10):
        lhs=design.T@(design*w[:,None])+penalty*np.eye(design.shape[1])
        c=np.linalg.solve(lhs,design.T@(residual*w))
        w=np.minimum(1.,cut/np.maximum(.1,abs(design@c-residual)))
    return grid,np.r_[0.,c]


def transform(x,model,upper=True):
    u=np.clip((x-LOW)/(HIGH-LOW),0.,1.)
    factor=u*u*(3.-2.*u) if upper else 1.
    return x+factor*np.interp(x,*model)


def learn(d):
    _,parent=load(d)
    use=development(d)
    return fit(parent[use][:,PRIMARY].max(1),d.ruler[use],*PARAMETERS)


def header(model):
    grid,c=model
    np.testing.assert_array_equal(grid,GRID)
    # Bound the derivative even in the transition region. Outside the
    # last knot the offset is constant and the slope returns to one.
    assert np.max(abs(np.diff(c)))/100.+1.5*np.max(abs(c))/(HIGH-LOW)<1.
    return ('#pragma once\n// Generated from the 468 development charts by ruler_l.py.\n'
        'namespace chart_radar::v53::ruler {\ninline constexpr double offset[]={\n'+
        ''.join('    '+format(v,'.12f')+',\n' for v in c)+'};\n}\n')


if __name__=="__main__":
    (ROOT/"offset.hpp").write_text(header(learn(Study())))
