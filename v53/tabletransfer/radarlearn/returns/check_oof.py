"""동결 뒤 OOF 5개만 내부 훈련 원곡의 RMS로 다시 적합해 스케일 공유 효과를 분리한다."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np
from train import make_real,block,design_synthetic,fit
from extract import rows,sha,write

def main(root):
    work=root/'radarlearn-20261204/returns'
    data=work.parent/'data'
    frozen=json.loads((work/'frozen.json').read_text())
    x=np.load(work/'real.npz');s=np.load(work/'synthetic.npz')
    keys=x['md5'].tolist();base=x['base'];axis=x['axis']
    raw=np.column_stack([base,x['x'][:,0,:]])
    tr=make_real(data,'train',keys,{k:i for i,k in enumerate(keys)},axis)
    result=[];fits=[]
    for fold in sorted({r[2] for r in tr}):
        fit_rows=[r for r in tr if r[2]!=fold];held=[r for r in tr if r[2]==fold]
        if {r[1] for r in fit_rows}&{r[1] for r in held}:raise ValueError('원곡 중복')
        scale=np.sqrt(np.mean(raw[[r[0] for r in fit_rows]]**2,axis=0));scale[scale==0]=1.
        X=raw/scale;prior=np.zeros(X.shape[1]);prior[0]=scale[0]/100
        b,it=fit(block(fit_rows,X,base),design_synthetic(s,scale)['train'],prior,frozen['selection_grid'])
        fits.append(dict(fold=fold,scale=scale.tolist(),beta=b.tolist(),iterations=it))
        for i,_,_,_,_ in held:result.append((keys[i],fold,100*float(X[i]@b)))
    old={r['md5']:float(r['JACK']) for r in rows(work/'train-oof.tsv')}
    delta=[abs(v-old[k]) for k,_,v in result]
    with (work/'oof-local-scale.tsv').open('w') as f:
        w=csv.writer(f,delimiter='\t',lineterminator='\n');w.writerow(['md5','fold','JACK']);w.writerows(sorted(result))
    write(work/'oof-local-fits.json',dict(source=sha(Path(__file__)),frozen=frozen['version'],folds=fits))
    write(work/'oof-local-check.json',dict(fits=len(fits),n=len(delta),max_abs_delta=max(delta),
                                  mean_abs_delta=float(np.mean(delta)),score_sha=sha(work/'oof-local-scale.tsv')))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path);main(p.parse_args().private)
