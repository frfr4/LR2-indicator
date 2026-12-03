"""Independent exercises for alternating digits, changing groups and shared fingers."""
import hashlib
import subprocess
import tempfile
from pathlib import Path
import numpy as np
from baseline import HERE
from inputs import keyed
from exercises import drills
from controls import bms


def more(exe):
    data={}
    for step in (9,11,14,17):
        def seq(masks):
            return [(120+j*step,masks[j%len(masks)]) for j in range(192)]
        def burst(lengths):
            tick=108
            hits=[]
            for length in lengths*8:
                for _ in range(length):
                    hits.append((tick,16))
                    tick+=step
                tick+=step
            return hits
        # Training lengths and lane differ from the held-back user example.
        cases=[(burst([4,2,1,3,2,4,2]),[3]),(burst([2,2,2,2,2,2,2,2,2]),[3]),
               (seq([4,2]),[2]),(seq([2,16]),[2]),
               (seq([5,2,5,2,80,32,80,32]),[0]),
               (seq([49,25,73,11]),[3]),(seq([7,13,28,56,112,97,67]),[4]),
               (seq([128,1,128,4,128,8]),[5])]
        for hits,tags in cases:
            body=bms(hits)
            data[hashlib.md5(body).hexdigest()]=body,tags
    with tempfile.TemporaryDirectory() as tmp:
        paths=[]
        for md,(body,_) in data.items():
            path=Path(tmp)/(md+".bms")
            path.write_bytes(body)
            paths.append(path)
        result=subprocess.check_output([Path(exe).resolve(),*paths],text=True)
    values=keyed(result.splitlines())
    assert list(values)==list(data)
    x=np.asarray(list(values.values()),float).reshape(len(data),6,-1)
    y=np.zeros((len(data),6),bool)
    for i,(_,tags) in enumerate(data.values()):
        y[i,tags]=True
    return x,y
