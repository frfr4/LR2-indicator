"""Merge native replay and summary-only estimates into the R chart catalog."""
import sys,gzip
from pathlib import Path
from axis_r import *
def read(path,keys):
    data=[s.split() for s in Path(path).read_text().splitlines()]
    assert [r[0] for r in data]==list(keys)
    return np.array([r[1:] for r in data],float)
def raw(rows,keys):
    with open('qold.tsv','w') as f:
        for row in rows:
            if row[0] in keys:print(*row[:9],sep='\t',file=f)
def main():
    c,md,pop,Y,train,fold,m,L,rich,timed=inputs()
    rows=parent()
    assert [r[0] for r in rows]==list(md)
    keys=md[timed]
    if '--prepare' in sys.argv:
        raw(rows,set(keys));return
    native=read('nativeR.tsv',keys)
    lamp=read('rfit.tsv',md)
    assert np.isfinite(native).all() and np.isfinite(lamp).all()
    check=np.max(np.abs(native[:,:2]-lamp[timed,:2]))
    print('gauge difference',check)
    assert check<1.e-7
    lamp[timed,:2]=native[:,:2]
    old=np.array([r[1:9] for r in rows],float)
    p,w=evidence(traces(md,timed),L[timed])
    d,_,ids,_,_,_=radar_inputs()
    dev=development_set(d)[ids]
    x=old[timed].copy()
    params=fit(x,p,w,dev,reference(d.hard[ids]))
    speed=read('live.tsv',keys).reshape(-1,3,2)
    x[:,3:5]=speed[:,1]
    expected=transform(x,p,w,*params)
    assert np.max(abs(expected-native[:,2:10]))<=.00500001
    before=native[:,10:].reshape(-1,3,2)
    assert np.all(np.diff(before,axis=1)>=0.)
    assert np.allclose(before[:,1],expected[:,3:5],atol=1.e-7,rtol=0.)
    assert not (native[:,2:10]<0.).any()
    for i,v in zip(ids,native):
        rows[i][1:9]=[f'{s:.2f}' for s in v[2:10]]
    for i,row in enumerate(rows):
        row[12:14]=[f'{s:.2f}' for s in lamp[i,1::-1]]
    assert sum(r[-1]=='summary' for r in rows)==3598
    text=''.join('\t'.join(r)+'\n' for r in rows)
    (OUT/'charts-v53r.tsv.gz').write_bytes(gzip.compress(text.encode(),mtime=0))
if __name__=='__main__':main()
