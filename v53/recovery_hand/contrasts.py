"""Compare motor tasks while keeping the notes and clock comparable."""
import hashlib
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from baseline import HERE
from inputs import write, keyed, NAMES
from controls import bms


def patterns():
    seq={}
    def cycle(name, keys, count=240, step=12):
        seq[name]=[(120+i*step,keys[i%len(keys)]) for i in range(count)]
    for step in (10,12,18):
        for name,keys in (("outside",(5,2)),("adjacent",(3,4)),("spread",(5,32)),
                          ("mirror",(80,32)),("free",(1,4)),("coupled",(1,2)),
                          ("pivot",(3,5)),("exchange",(3,12)),("alternating",(1,16))):
            cycle(name+str(step),keys,step=step)
    def chunks(name, lengths, lane=1, step=12, repeat=9):
        rows=[]
        tick=120
        for n in lengths*repeat:
            for _ in range(n):
                rows.append((tick,lane))
                tick+=step
            tick+=step
        seq[name]=rows
    for step in (10,12,18):
        chunks("balanced"+str(step),[3,2,3,2,3,2,3],step=step)
        chunks("varying"+str(step),[3,1,2,3,5,1,3],step=step)
        chunks("sorted"+str(step),[1,1,2,3,3,3,5],step=step)
        chunks("triples"+str(step),[3]*6,step=step)
    cycle("together",(17,0,17,0,17,0))
    cycle("staggered",(1,16,1,16,1,16))
    for name,positions in (("downbeat",(0,)),("late",(1,)),("shifting",(0,4,8))):
        keys=[1<<(i%3) for i in range(9)]
        for j in (range(positions[0],9,3) if len(positions)==1 else positions):
            keys[j]|=32
        cycle(name,keys,count=270)
    # Keep keyboard timestamps, number of scratches and chart length fixed.
    # The only change is whether the platter follows the same clock.
    keys=[(120+12*i,[1,4,16,64][i%4]) for i in range(241)]
    for name,shift in (("deck_on",0),("deck_between",6)):
        seq[name]=sorted(keys+[(120+24*i+shift,128) for i in range(120)])
    return seq


def measure(exe):
    cases=patterns()
    with tempfile.TemporaryDirectory() as tmp:
        paths={}
        for name,events in cases.items():
            body=bms(events)
            path=Path(tmp)/(hashlib.md5(body).hexdigest()+".bms")
            path.write_bytes(body)
            paths[name]=path
        result=subprocess.check_output([Path(exe).resolve(),*dict.fromkeys(paths.values())],text=True)
        rows=keyed(result.splitlines())
    return {name:np.array(rows[path.stem],float).reshape(6,-1) for name,path in paths.items()}


def report(exe):
    cases=patterns()
    features=measure(exe)
    rows=[]
    for name,x in features.items():
        events=cases[name]
        rows.append([name,sum(k.bit_count() for _,k in events),events[-1][0]-events[0][0],
                     *np.round(x[1,83:120:5],4)])
    write(HERE/"results/hand-tests.tsv",["pattern","heads","ticks","split","opposition",
          "pivot","uneven","phase","groups","skips","rhythm"],rows)
    for step in ("10","12","18"):
        values=lambda name:features[name+step][1,83:120:5]
        np.testing.assert_allclose(values("outside"),values("mirror"))
        assert values("outside")[0]>values("adjacent")[0]
        assert values("coupled")[1]>values("free")[1]
        assert values("varying")[5]>values("balanced")[5]>0.
        assert values("triples")[5]==0.
    assert features["shifting"][1,103]>features["downbeat"][1,103]
    return features

def scores(exe):
    values={key:val[:,0] for key,val in measure(exe).items()}
    write(HERE/"results/hand-scores.tsv",["pattern",*NAMES],
          [[name,*v] for name,v in values.items()])
    for step in ("10","12","18"):
        def v(name):
            return values[name+step]
        np.testing.assert_array_equal(v("outside"),v("mirror"))
        assert v("outside")[0]>v("adjacent")[0]>v("spread")[0]
        assert v("coupled")[2]>v("free")[2]
        assert v("varying")[3]>v("balanced")[3]
        assert v("varying")[3]>v("sorted")[3]
        assert v("varying").argmax()==3
        # The same number of notes, same duration and the same multiset of
        # group sizes cannot reveal the order in which the player must stop.
        events=patterns()
        for name in ("varying","sorted","balanced"):
            seq=events[name+step]
            assert len(seq)==162 and seq[-1][0]==events["varying"+step][-1][0]
    np.testing.assert_array_equal(values["deck_on"][:5],values["deck_between"][:5])
    assert values["deck_on"][5]!=values["deck_between"][5]
    print(len(values),"timed hand comparisons passed")


if __name__=="__main__":
    import sys
    report(sys.argv[1])
    if len(sys.argv)>2:
        scores(sys.argv[2])
