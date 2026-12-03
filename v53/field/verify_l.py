"""Verify all clocks against the frozen C++ scorer, optionally including original files."""
from pathlib import Path
import sys
import gzip

import numpy as np
from clock_l import Study, clocks, measure
from cohort_l import K, PRIMARY, prior
from audit_k import keyed


def verify(d,exe,direct=None):
    ids,x=measure(d,exe,clocks(d))
    assert x.shape==(2623,6,4) and np.isfinite(x).all() and x.min()>=0.
    k,evidence,ref,l=x.transpose(2,0,1)
    with gzip.open(K/"results/charts-v53k.tsv.gz","rt") as f:
        old=keyed(f.read().splitlines())
    known=prior(d)
    truth=np.asarray([old[d.keys[i]][:8] for i in ids if known[i]],float)[:,PRIMARY]
    np.testing.assert_array_equal(k[prior(d)[ids]],truth)
    np.testing.assert_array_equal(k[:,[1,4,5]],l[:,[1,4,5]])
    assert (l>=k).all()
    if direct:
        raw=keyed(Path(direct).read_text().splitlines())
        assert set(raw)==set(np.array(d.keys)[ids])
        source=np.array([raw[d.keys[i]] for i in ids],float).reshape(x.shape)
        np.testing.assert_allclose(x,source,rtol=0,atol=1.e-7)
        np.testing.assert_array_equal(x[:,:,[0,3]],source[:,:,[0,3]])
        print("direct max deviation",np.max(abs(x-source)))
    print(len(ids),"charts, no reductions, unchanged TECH, CHORD and SCRATCH")
    return ids,x


if __name__=="__main__":
    ids,x=verify(Study(),*sys.argv[2:])
    np.savez(sys.argv[1],ids=ids,x=x)
