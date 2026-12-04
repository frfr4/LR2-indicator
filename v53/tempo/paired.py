"""Compare best lamps for common players. Write aggregates only."""
import csv,io,sys,hashlib,zipfile
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
OUT=HERE/'results'
P=HERE.parent/'cadence/results'
def load(path):
    data=Path(path).read_bytes()
    assert hashlib.sha256(data).hexdigest()=='46c151f5536f8c0e2ca2702003e229a712e81bfb3df81bd26e0a7018d08db945'
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        with np.load(io.BytesIO(archive.read('observations.npz'))) as obs:
            keys,u,i,v=(obs[col] for col in ['md5','u','i','lamp'])
    assert len(i)==10383721 and u.max()+1==73920
    return keys,u,i,v
def main(path):
    keys,u,i,v=load(path)
    with (P/'neighbours.tsv').open(encoding='utf8') as src:
        rows=list(csv.DictReader(src,delimiter='\t'))
    a,b=list(dict.fromkeys(r['example'] for r in rows))
    groups=[[r['md5'] for r in rows if r['example']==k] for k in (a,b)]
    want=[a,b,*groups[0],*groups[1]]
    lookup=np.full(len(keys),-1,dtype=int)
    for j,k in enumerate(want):
        if k in keys:lookup[np.where(keys==k)[0][0]]=j
    grid=np.zeros((len(want),73920),dtype=np.uint8)
    sel=lookup[i]>=0
    grid[lookup[i[sel]],u[sel]]=v[sel]
    assert np.count_nonzero(grid)==sel.sum()
    stats=[]
    for j,k in [(0,1),*((j,k) for j in range(2,27) for k in range(27,52))]:
        both=(grid[j]>0)&(grid[k]>0)
        if not both.any():continue
        row=[want[j],want[k],both.sum()]
        for gate in [2,3,4]:
            x=grid[j,both]>=gate;y=grid[k,both]>=gate
            row.extend([sum(x&~y),sum(y&~x),sum(x&y),sum(~x&~y)])
        stats.append(row)
    with (OUT/'matched.tsv').open('w') as dst:
        w=csv.writer(dst,delimiter='\t',lineterminator='\n')
        w.writerow(['left','right','both_played',*[f'{g}_{k}' for g in ('easy','normal','hard') for k in ('left_only','right_only','both','neither')]])
        w.writerows(stats)
    print(stats[0])
    for n in (25,50,100):
        use=np.array([r[2:] for r in stats[1:] if r[2]>=n])
        if not len(use):continue
        for idx in [1,5,9]:
            diff=(use[:,idx]-use[:,idx+1])/use[:,0]
            print('minimum shared',n,'gate',idx,'pairs',len(use),'positive/tied/negative',sum(diff>0),sum(diff==0),sum(diff<0),'median pp',round(np.median(diff)*100,2))
if __name__=='__main__':main(sys.argv[1])
