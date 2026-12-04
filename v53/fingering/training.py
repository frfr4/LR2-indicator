"""Chart features and family-isolated development experiments for v53S."""
from pathlib import Path
import sys, csv, gzip, json
import numpy as np
from scipy.linalg import cho_factor,cho_solve
from scipy.optimize import nnls
HERE=Path(__file__).resolve().parent
OUT=HERE/'results'
R=HERE.parent/'balance'
sys.path.insert(0,str(R))
import fit_r as old
from fit_r import inputs,features,expanded,traces,kernel,latent,stars,emit
from scipy.spatial.distance import cdist

def write(name,head,values):
    import io
    fp=io.StringIO()
    csv.writer(fp,delimiter='\t',lineterminator='\n').writerows([head,*values])
    data=fp.getvalue().encode()
    (OUT/name).write_bytes(gzip.compress(data,mtime=0) if name.endswith('.gz') else data)

def read_table(path):
    with gzip.open(path,'rt') as f:return np.array([r.split() for r in f])

def dataset():
    c,md,pop,y,dev,fold,m,L,rich,timed=inputs()
    B,_,F=features(L,rich)
    trace=traces(md,timed)
    Z=expanded(B[timed],trace)
    selected=np.loadtxt('s_hands.tsv',usecols=0,dtype=str)
    assert np.array_equal(selected,md[timed])
    hand=np.loadtxt('s_hands.tsv',usecols=range(1,721)).reshape(-1,6,2,6,10)
    assert np.isfinite(hand).all() and hand.min()>=0.
    assert np.array_equal(selected,np.loadtxt('sequence_s.tsv',usecols=0,dtype=str))
    sequence=np.loadtxt('sequence_s.tsv',usecols=range(1,73)).reshape(-1,6,12)
    assert np.isfinite(sequence).all() and sequence.min()>=0.
    tab=read_table(R/'results/charts-v53r.tsv.gz')
    assert np.array_equal(tab[:,0],md)
    np.savez('s_inputs.npz',md=selected,T=timed,titles=np.array(c.titles)[timed],family=c.family[timed],
        Y=y[timed],pop=pop[timed],dev=dev[timed],fold=fold[timed],m=m,L=L[timed],hand=hand,
        R=tab[timed,13:11:-1].astype(float),radar=tab[timed,1:9].astype(float),Z=np.array(Z),
        F=np.array(F)[:,timed],split=c.split[timed],trace=trace,sequence=sequence)
def load():
    with np.load('s_inputs.npz',allow_pickle=False) as d:return {k:d[k] for k in d.files}

def metric(guess,truth):
    e=np.abs(np.rint(100*guess)-np.rint(100*truth))*.01
    g=abs(np.diff(np.rint(100*guess)-np.rint(100*truth),axis=1))*.01
    v=[]
    for j,t in enumerate([e[:,0],e[:,1],g[:,0]]):
        u=np.isfinite(t);t=t[u]
        v.extend([len(t),*np.round([t.mean(),np.median(t),np.quantile(t,.9),np.mean(t*t)**.5],5)])
        if j<2:
            y=truth[u,j];v.append(int(sum((t<np.where(y<25,.30,.20))&(y<=28))))
    return v
METRICS=[g+'_'+n for g in ['easy','hard','gap'] for n in ['n','mae','median','p90','rmse','strict'] if not(g=='gap' and n=='strict')]
if __name__=='__main__':dataset()
