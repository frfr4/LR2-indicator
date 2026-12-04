from pathlib import Path
import sys
BASE=Path(__file__).resolve().parent
T=BASE.parent/'rounds'
sys.path.insert(0,str(T))
import common
from common import *
ROOT=BASE/'results'
from batch import *
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp

def redirect(path):
    common.OUT=path
    import batch
    batch.OUT=path
    path.mkdir(parents=True,exist_ok=True)
def pool():
    return ProcessPoolExecutor(max_workers=int(os.getenv('U_JOBS','4')),mp_context=mp.get_context('fork'))

def extended(item):
    k,s=item
    weights,p=choose(cross(D,X,s,0),D['m'],R0,Y)
    return describe(f'T{N:02d}_{k:02d}',N,s,weights,p,Y)
def resume(count=32):
    global D,X,R0,Y,N
    redirect(ROOT/'extension')
    D=load();X=init(D);R0=reference(D,0);Y=D['Y'][np.isfinite(D['Y'][:,0])]
    key=data_hash([T/'model.py',T/'batch.py',T/'common.py','s_inputs.npz',*[auxpath(0,k) for k in range(5)]])
    path=Path('u_extend')/(key+'.json')
    path.parent.mkdir(exist_ok=True)
    old=Path('t_checkpoints')/path.name
    if path.exists():rows=json.loads(path.read_text())
    elif old.exists():rows=json.loads(old.read_text())[:161]
    else:
        first=combine(cross(D,X,Trial(),0),D['m'],R0,BASE_BLEND)
        rows=[describe('S',0,Trial(),BASE_BLEND,first,Y)]
    for N in range(1,count+1):
        seen={r['id']:r['params'] for r in rows}
        pending=[]
        for k,s in enumerate(propose(N,[r for r in rows if 0<r['round']<N])):
            label=f'T{N:02d}_{k:02d}'
            if label in seen:assert seen[label]==asdict(s)
            else:pending.append((k,s))
        if pending:
            with pool() as p:
                for item in p.map(extended,pending):
                    rows.append(item)
                    dump(path,rows)
        current=rows[:1+N*WIDTH]
        if N==16:
            archive(current)
            assert (common.OUT/'trials.tsv').read_bytes()==(T/'results/trials.tsv').read_bytes()
        if N>=17:
            archive(current)
            win=min(current,key=lambda r:r['loss'])
            print(N,win['id'],win['loss'],win['metrics'][1::6],flush=True)
    assert len({tuple(asdict(Trial(**r['params'])).values()) for r in current})==len(current)
    confirm(D,X,current)
if __name__=='__main__':resume()
