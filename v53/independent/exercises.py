"""Generate timing contrasts for training. The exact regression BMS are separate."""
import hashlib
from pathlib import Path
import subprocess
import tempfile

import numpy as np

from inputs import keyed
from controls import bms

def drills(exe):
    entries = {}
    for step in (10, 11, 13, 16):
        def rows(masks, start=96, n=240):
            return [(start+i*step, masks[i % len(masks)]) for i in range(n)]
        hand = rows((56, 1, 70, 8, 7, 16, 104, 2))
        layered = rows((112,4,11,32,84,2,41,16))
        jump = rows((3, 4, 24, 64, 5, 8, 96, 2))
        patterns = [
            (rows((1,4,16,64,2,8,32)), [2]),
            (jump, [0]), (hand, [0]),
            (rows((8,)), [3]), (rows((9,)), [4]),
            (rows((17,33,48)), [4]), (rows((69,9)), [3]),
            (layered, [0]),
            (layered+rows((2,), start=96+240*step+480), [0,3]),
            (hand+rows((4,), start=96+240*step+960), [0,3]),
            ([(t, k | (128 if i%2 else 0)) for i,(t,k) in enumerate(jump)], [0,5]),
            (rows((128,)), [5]),
        ]
        for seq, roles in patterns:
            body = bms(seq)
            md = hashlib.md5(body).hexdigest()
            entries[md] = body, roles
    with tempfile.TemporaryDirectory() as td:
        files=[]
        for key, (body, _) in entries.items():
            path = Path(td)/(key+".bms")
            path.write_bytes(body)
            files.append(path)
        raw = subprocess.check_output([Path(exe).resolve(),*files], text=True)
    table=keyed(raw.splitlines())
    assert list(table) == list(entries)
    x=np.array(list(table.values()),float).reshape(len(entries),6,-1)
    tags=np.zeros((len(entries),6),bool)
    for i, (_,roles) in enumerate(entries.values()):
        tags[i,roles]=True
    return x,tags

if __name__=="__main__":
    import sys
    x,p=drills(sys.argv[1])
    np.savez(sys.argv[2],x=x,p=p)
