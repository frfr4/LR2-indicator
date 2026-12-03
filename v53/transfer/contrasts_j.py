"""Same clock and note counts, different returns, grips and gauge risks."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from audit_j import HERE, NAMES, write, keyed
import contrasts_i
from controls import bms


def samples():
    cases={}
    for step in (10,12,18):
        def chart(keys):
            return bms([(120+i*step,keys[i%len(keys)]) for i in range(240)])
        # Same lane counts. A repeated shape after an intervening hand
        # alternation versus the same chords in a longer cycle.
        for name,keys in [("pair",(3,48,3,48,12,96,12,96)),("cycle",(3,48,12,96,3,48,12,96)),
                          ("fixed",(3,5,9,17)),("pass",(3,5,9,24,40,48)),
                          ("sync",(129,4,1,132,1,4)),("shift",(129,1,4,129,4,4))]:
            cases[name+str(step)]=chart(keys)
    for total in (400,240,239,160,80,0):
        cases["total"+str(total)]=cases["pair12"].replace(b"#TOTAL 400",f"#TOTAL {total}".encode())
    return cases


def compare(exe,cases):
    with tempfile.TemporaryDirectory() as tmp:
        paths={}
        for name,body in cases.items():
            path=Path(tmp)/(hashlib.md5(body).hexdigest()+".bms")
            path.write_bytes(body)
            paths[name]=path
        output=subprocess.check_output([Path(exe).resolve(),*dict.fromkeys(paths.values())],text=True)
        rows=keyed(output.splitlines())
        return {name:np.array(rows[path.stem],float).reshape(6,-1) for name,path in paths.items()}


def check(measure,fitted):
    contrasts_i.HERE=HERE
    contrasts_i.check(measure,fitted)
    cases=samples()
    x=compare(measure,cases)
    y={k:v[:,0] for k,v in compare(fitted,cases).items()}
    write(HERE/'results/transfer-tests.tsv',["case","pulse","identical","fixed","passed","phase","risk",*NAMES],
          [[name,*np.round(x[name][3:5,228:230].ravel(),5),*np.round(x[name][5,231:233],5),*y[name]] for name in x])
    for step in ("10","12","18"):
        assert np.all(x["pair"+step][3,228:230]>x["cycle"+step][3,228:230])
        assert x["fixed"+step][4,229]==0.
        assert min(x["pass"+step][4,228:230])>0.
        assert x["sync"+step][5,231]>x["shift"+step][5,231]
    fast,mid,slow=(y["pass"+str(step)][4] for step in (10,12,18))
    assert fast>mid>slow and fast>1.5*slow
    # Repeating 13-2 and full-hand exchanges must not acquire an artificial
    # JACK lead from a regularly returning pair alone.
    original=contrasts_i.contrasts.measure(fitted)
    for step in ("10","12","18"):
        for key in ("outside","exchange"):
            assert original[key+step][0,0]>original[key+step][3,0]
    for total in (0,240,400):
        np.testing.assert_array_equal(y["pair12"],y["total"+str(total)])
    for low,high in ((80,160),(160,239),(239,240)):
        left,right="total"+str(low),"total"+str(high)
        np.testing.assert_array_equal(x[left][:,:232],x[right][:,:232])
        assert y[left][5]==0 and y[right][5]==0
        assert np.all(y[left]>=y[right]) and y[left][3]>y[right][3]
    print(len(x),"return, anchor, phase and header controls passed")


if __name__=="__main__":
    check(*sys.argv[1:])
