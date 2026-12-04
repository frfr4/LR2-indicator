"""Compare two independent calculator paths and update only timed lamp estimates."""
from training import *
def main():
    d=load();keys=d['md']
    for path in ['s_lamps.tsv','native_s.tsv']:
        assert np.array_equal(np.loadtxt(path,dtype=str,usecols=0),keys)
    mass=np.loadtxt('s_lamps.tsv',usecols=(1,2))
    a=np.loadtxt('native_s.tsv',usecols=range(1,19))
    z=a[:,:2];prev=a[:,2:4];g=a[:,12:].reshape(-1,3,2)
    assert np.isfinite(a).all() and (np.diff(g,axis=1)>=0.).all()
    assert np.array_equal(np.round(g[:,1],2),d['radar'][:,3:5])
    assert np.array_equal(a[:,4:12],d['radar'])
    assert np.array_equal(np.round(prev,2),d['R'])
    delta=abs(.8*mass+.2*prev-z)
    print('max native difference',delta.max())
    assert delta.max()<1e-7
    assert np.array_equal(np.round(.8*mass+.2*prev,2),np.round(z,2))
    base=read_table(R/'results/charts-v53r.tsv.gz')
    assert np.array_equal(base[d['T'],0],keys)
    for i,v in zip(np.flatnonzero(d['T']),z):
        base[i,12:14]=[f'{x:.2f}' for x in v[::-1]]
    data=''.join('\t'.join(row)+'\n' for row in base).encode()
    (OUT/'charts-v53s.tsv.gz').write_bytes(gzip.compress(data,mtime=0))
    print('outside',*metric(z[~d['dev']],d['Y'][~d['dev']]))
    print('inversions',sum(z[:,0]>z[:,1]))
if __name__=='__main__':main()
