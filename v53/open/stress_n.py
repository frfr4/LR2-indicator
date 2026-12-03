from replay_n import *
from timeline_k import inputs
from concurrent.futures import ThreadPoolExecutor
import subprocess

def replay(d,exe,workers=4,width=133):
    events=inputs_n(d)
    keys=sorted(events,key=d.index.get)
    def batch(start):
        part=keys[start:start+40]
        data=''.join(inputs(d,{k:events[k] for k in part}))
        out=subprocess.check_output([exe],input=data,text=True)
        assert [r.split('\t',1)[0] for r in out.splitlines()]==part
        return np.array([np.fromstring(r.split('\t',1)[1],sep=' ') for r in out.splitlines()])
    with ThreadPoolExecutor(max_workers=workers) as pool:
        v=np.concatenate(list(pool.map(batch,range(0,len(keys),40))))
    return np.array([d.index[k] for k in keys]),v.reshape(len(keys),5,width)
if __name__=='__main__':
    ids,v=replay(Study(),Path(sys.argv[1]).resolve())
    np.savez(sys.argv[2],ids=ids,v=v)
    print(len(ids),'charts at normal speed, mirrored, keyboard only, 98% and 102%')
