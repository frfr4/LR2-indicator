"""동결한 후보의 개발 구간별 실패와 1차·정밀 선발의 순위를 분리해 보존한다."""
import json
from pathlib import Path
import sys

import numpy as np
from scipy.stats import spearmanr
from movement_inputs import common,data,FIELDS,stats


def main():
    root=Path(sys.argv[1]).resolve()
    record=json.loads((root/'model.json').read_text())
    final=(root/record['weights_file']).parent
    common.OUT=final
    d=data()
    names=('S','S_recovery',record['candidate'],'default_TOTAL','uniform_default')
    dev=d['dev'];y=d['Y']
    relative=d['L'][:,34]/d['L'][:,35]
    hand=d['hand'][:,:,:,1,8]
    span=(np.ptp(hand,axis=1)/hand.mean(axis=1)).mean(axis=1)
    groups={'all':dev,'below_1':y[:,0]<1,'1_to_3':(y[:,0]>=1)&(y[:,0]<4),
            '4_to_14':(y[:,0]>=4)&(y[:,0]<15),'15_to_24':(y[:,0]>=15)&(y[:,0]<25),
            '25_to_28':(y[:,0]>=25)&(y[:,0]<=28),'above_26':y[:,0]>26,
            'low_recovery':relative<1,'normal_or_above':relative>=1,
            'large_layout_spread':span>=np.quantile(span[dev],.75)}
    lines=[]; means=[]
    for name in names:
        rows=[]
        for rep in (0,1,2):
            pred=np.full_like(y,np.nan)
            for k in range(5):
                test=dev&(common.folds(d,rep)==k)
                with np.load(final/f'cv_{name}_{rep}_{k}.npz') as f: pred[test]=f['values']
            vals=[]
            for label,region in groups.items():
                i=region & dev & np.isfinite(y[:,0])
                if i.any(): vals.append(stats(pred[i],y[i]))
                else: vals.append(np.full(len(FIELDS),np.nan))
                lines.append([name,rep,label,int(i.sum()),*vals[-1]])
            rows.append(vals)
        for (label,region),result in zip(groups.items(),np.mean(rows,axis=0)):
            i=region&dev&np.isfinite(y[:,0])
            means.append([name,label,int(i.sum()),*result])
    common.save('dev_bands.tsv',['model','group','charts',*FIELDS],means)
    import csv,gzip
    with (final/'confirm.tsv').open() as f:
        trials={}
        for r in csv.DictReader(f,delimiter='\t'):
            if r['model'].startswith('r'):
                trials.setdefault(r['model'],[]).append(float(r['loss']))
    with gzip.open(final/'screen.tsv.gz','rt') as f:
        previous={f"r{r['round']}_{r['trial']}":float(r['loss']) for r in csv.DictReader(f,delimiter='\t')}
    points=sorted((previous[k],np.mean(v),k) for k,v in trials.items())
    correlation=float(spearmanr([p[0] for p in points],[p[1] for p in points]).statistic)
    common.dump(final/'diagnosis.json',{'finalists':len(points),'screen_vs_confirm_spearman':correlation,
           'best_screen_in_finalists':points[0][2],'best_confirm_in_finalists':min(points,key=lambda p:p[1])[2]})

if __name__=='__main__':
    main()
