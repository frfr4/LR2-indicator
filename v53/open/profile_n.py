from replay_n import Study, inputs_n, np, HERE, sys
from price_k import development, learn, kernel, export
from select_upper import support
from evaluate_g import reference
from pathlib import Path
import subprocess

def profile(d,ids,x,exe):
    events=inputs_n(d)
    data=[]
    for i,rows in zip(ids,x,strict=True):
        keys=events[d.keys[i]][0]
        data.append(' '.join(map(str,[len(keys),*(f"{t} {k}" for t,k in keys),*rows[0,204:228]])))
    raw=subprocess.check_output([Path(exe).resolve()],input='\n'.join(data)+'\n',text=True)
    out=np.fromstring(raw,sep=' ').reshape(len(ids),121)
    np.testing.assert_allclose(out[:,0],x[:,0,238],rtol=1.e-11)
    return out[:,1:]

if __name__=='__main__':
    d=Study()
    a=np.load(sys.argv[1])
    ids=a['ids']
    x=a['x'][:,:,1:]
    prof=profile(d,ids,x,sys.argv[2])
    dev=development(d)|support(d)
    y=d.ruler.copy()
    y[support(d)]=reference(d.hard[support(d)])
    np.savez(sys.argv[3],profile=prof,dev=dev[ids],target=y[ids],ids=ids)
