"""Independently quantize 98% and 102% source files to whole microseconds."""
from pathlib import Path
import numpy as np,csv,gzip,io
def rows(path):
    data=[r.split() for r in Path(path).read_text().splitlines()]
    return [r[0] for r in data],np.array([r[1:] for r in data],float)
def main():
    ids,a=rows('live.tsv');keys,b=rows('real.tsv')
    assert ids==keys and len(ids)==2835
    current=np.c_[b[:,:2],a[:,2:4],b[:,2:]]
    dif=np.diff(current.reshape(-1,3,2),axis=1)
    assert (dif>=0.).all() and np.isfinite(current).all()
    gap=np.abs(current-a)
    print('redecoded',len(ids),'worst difference',gap.max(),'charts beyond 1 point',sum(gap.max(1)>1))
    text=io.StringIO()
    w=csv.writer(text,delimiter='\t',lineterminator='\n')
    w.writerow(['md5',*[f'{g}_{a}' for g in [98,100,102] for a in ['jack','chord']],'worst_source_delta'])
    for i,key in enumerate(ids):w.writerow([key,*np.round(current[i],6),round(gap[i].max(),6)])
    (Path(__file__).resolve().parent/'results/redecoded.tsv.gz').write_bytes(gzip.compress(text.getvalue().encode(),mtime=0))
if __name__=='__main__':main()
