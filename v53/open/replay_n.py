"""Recover M inputs from the checked-in clocks and verify all six native axes."""
from probe import HERE, before, targets
import sys, gzip, numpy as np
from pathlib import Path
sys.path.insert(0,str(HERE.parent/'range'))
from calibration_m import Study, source, original, decode, measure, PRIMARY, NAMES, reference

def inputs_n(d):
    events=source(d,original(d))
    missing=targets()
    for part in sorted((HERE/'events').glob('added-*.tsv.gz')):
        with gzip.open(part,'rt') as f:
            for line in f:
                key,pair=decode(line)
                missing.remove(key)
                assert key not in events
                events[key]=pair
    assert not missing and len(events)==2835
    return events

def auxiliary(d,ids):
    with gzip.open(HERE/'events/observations.tsv.gz','rt') as f:
        rows={v[0]:v[1:] for v in map(str.split,f)}
    assert len(rows)==len(ids)==2835
    return np.array([rows[d.keys[i]] for i in ids],float)

if __name__=='__main__':
    d=Study()
    ids,x=measure(d,Path(sys.argv[1]),inputs_n(d))
    aux=auxiliary(d,ids)
    np.testing.assert_array_equal(x[:,:,0],aux[:,PRIMARY])
    np.savez(sys.argv[2],ids=ids,x=x,aux=aux)
    print('M matched',len(ids),x.shape,flush=True)
