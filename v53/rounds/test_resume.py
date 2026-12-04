"""Re-run a truncated last round and compare it with the uninterrupted history."""
from common import *
import batch,tempfile

def main():
    d=load()
    # Deliberately corrupt excluded targets before initializing the search.
    d['Y'][~d['dev']]=1234567.
    X=batch.init(d)
    assert np.isnan(d['Y'][~d['dev']]).all()
    digest=data_hash([HERE/'model.py',HERE/'batch.py',HERE/'common.py','s_inputs.npz',*[auxpath(0,k) for k in range(5)]])
    full=json.loads((Path('t_checkpoints')/(digest+'.json')).read_text())
    n=(len(full)-1)//batch.WIDTH
    assert n>=2 and len(full)==1+n*batch.WIDTH
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as scratch:
        cache=Path(scratch)
        dump(cache/(digest+'.json'),full[:-2])
        # Keep the archived public summaries intact during this fault test.
        batch.archive=lambda rows:None
        rows=batch.search(d,X,n,cache)
        assert rows==full
    print('Verified partial-round replay and isolation of excluded targets.')
if __name__=='__main__':main()
