"""Run the native profile probe on installed P with the original physical units."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'returns'))
from baseline_o import *
from stress_n import replay
from price_k import development
from select_upper import support
from evaluate_g import reference
def development_set(d):
    # Leave entire families of all reference questions, reserved and holdout
    # charts out of fitting. These keys only exclude rows, never select prices.
    requests={'38f7d300a2ba8c3289af529595566cc3','093a8d66b89944db9e42aa2321b4f637',
              '3dc2a8614c4ab1dad9ec9db83a9c9576'}
    blocked=(d.c.split!='development')|d.p.any(1)|np.isin(d.keys,list(requests))
    eligible=~np.isin(d.c.family,d.c.family[blocked])
    mask=eligible&d.other&np.isfinite(d.hard)
    mask&=d.c.motion[:,87]==0  # incomplete held-turntable timeline
    assert not set(d.c.family[mask])&set(d.c.family[blocked])
    return mask
if __name__=='__main__':
    d=Study()
    ids,v=replay(d,Path(sys.argv[1]).resolve(),width=129)
    train=development_set(d)
    from report_n import reference as scale
    y=scale(d.hard)
    np.savez(sys.argv[2],ids=ids,v=v,dev=train[ids],target=y[ids])
