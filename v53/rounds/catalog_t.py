"""Check gauge predictions, axis identity and the complete offline catalog."""
from common import *
def main():
    d=load();keys=d['md']
    for path in ['t_lamps.tsv','native_t.tsv']:
        assert np.array_equal(np.loadtxt(path,dtype=str,usecols=0),keys)
    t=np.loadtxt('t_lamps.tsv',usecols=(1,2))
    a=np.loadtxt('native_t.tsv',usecols=range(1,19))
    z=a[:,:2];r=a[:,2:4];speed=a[:,12:].reshape(-1,3,2)
    assert np.isfinite(a).all() and (np.diff(speed,axis=1)>=0.).all()
    assert np.array_equal(np.round(speed[:,1],2),d['radar'][:,3:5])
    assert np.array_equal(a[:,4:12],d['radar']) and np.array_equal(np.round(r,2),d['R'])
    share=json.loads((OUT/'frozen.json').read_text())['weights'][3]
    estimate=(1.-share)*t+share*r
    delta=abs(estimate-z)
    print('max native difference',delta.max())
    assert delta.max()<1e-7 and np.array_equal(np.round(estimate,2),np.round(z,2))
    base=read_table(S/'results/charts-v53s.tsv.gz')
    assert np.array_equal(base[d['T'],0],keys)
    for i,v in zip(np.flatnonzero(d['T']),z):
        base[i,12:14]=[f'{x:.2f}' for x in v[::-1]]
    data=''.join('\t'.join(row)+'\n' for row in base).encode()
    atomic(OUT/'charts-v53t.tsv.gz',gzip.compress(data,mtime=0))
    print('outside',*metric(z[~d['dev']],d['Y'][~d['dev']]))
    print('inversions',sum(z[:,0]>z[:,1]))
if __name__=='__main__':main()
