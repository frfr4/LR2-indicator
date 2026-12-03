"""Preserve the units of the existing movement detectors using development medians only.
Input is the read-only O probe emitted on the archived clocks before installing P.
No individual O score, target rating or classification is used as an input at runtime.
"""
from pathlib import Path
import numpy as np,sys,csv,gzip
HERE=Path(__file__).resolve().parent
def measured(path):
    with gzip.open(HERE.parent/'risk/results/audit-6238.tsv.gz','rt') as src:
        meta={r['md5']:r for r in csv.DictReader(src,delimiter='\t')}
    ids=[];rows=[]
    for line in Path(path).open():
        md,rest=line.split('\t',1)
        ids.append(md);rows.append(np.fromstring(rest,sep=' '))
    assert len(ids)==len(set(ids))==2835
    return ids,np.array(rows),[meta[k] for k in ids]
if __name__=='__main__':
    ids,x,rows=measured(sys.argv[1])
    use=np.array([r['split']=='development' and r['walkure_hard']!='' for r in rows])
    def scale(old,new):
        mask=use&(old>0)&(new>0)
        return np.median(old[mask]/new[mask])
    def basis(i,j):
        rate=x[:,42+i];work=x[:,62+i]
        return rate**(1-j)*work**j
    powers=[0,.10,.24]
    key=[scale(x[:,j],basis(j%8,powers[j//8])) for j in range(24)]
    deck=[scale(x[:,24+j],basis(8+j//3,powers[j%3])) for j in range(15)]
    with (HERE/'units.hpp').open('w') as f:
        print('#pragma once\nnamespace chart_radar::v53::cadence {',file=f)
        print('// Unit conversions only. Each channel has a single all-span demand.',file=f)
        for name,v in [('keyScale',key),('deckScale',deck)]:
            print('inline constexpr double '+name+'[]={'+','.join('%.9g'%k for k in v)+'};',file=f)
        print('}',file=f)
    print('unit population',use.sum(),'historical hold evidence',(x[:,39]>0).sum())
    for j in (42,44,45,49,56,57,58,59,60,61):
        print(j,np.round(np.quantile(x[:,j],[0,.1,.5,.9,.99,1]),3))
