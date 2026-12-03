"""Append an unrelated passage, keeping every existing note and timestamp."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

from inputs import HERE, NAMES, keyed, write, PRIMARY
from controls import bms


def check(exe):
    phrases = {
        "NOTES": (7,16,104,2,21,32,74,1),
        "DELAY": (1,8,2,16,4,32,64),
        "JACK": (4,),
        "CHORD": (12,),
        "SCRATCH": (128,),
        "TECH": (3,3,5,5),
    }
    def sequence(name, step, count, tick=96):
        events = []
        for i in range(count):
            events.append((tick,phrases[name][i%len(phrases[name])]))
            tick += step*(2 if name=="TECH" and i%2 else 1)
        return events

    with tempfile.TemporaryDirectory() as td:
        files = {}
        def emit(events):
            data=bms(events)
            key=hashlib.md5(data).hexdigest()
            files[key]=Path(td)/(key+".bms")
            files[key].write_bytes(data)
            return key

        checks = []
        for step, count, pause in ((8,48,180),(12,240,975),(17,511,1920)):
            for a in phrases:
                first=sequence(a,step,count)
                src=emit(first)
                for b in phrases:
                    if a==b:
                        continue
                    after=sequence(b,step,2*count,first[-1][0]+pause)
                    dst=emit(first+after)
                    checks.append((a,b,step,count,pause,src,dst))
        raw=subprocess.check_output([Path(exe).resolve(),*files.values()],text=True)
        table=keyed(raw.splitlines())
    results=[]
    for a,b,step,count,pause,src,dst in checks:
        idx=PRIMARY[NAMES.index(a)]
        left,right=float(table[src][idx]),float(table[dst][idx])
        results.append([a,b,step,count,pause,left,right,round(right-left,2)])
    write(HERE/"results/phrases.tsv",["first","next","step_ticks","rows","pause_ticks","before","after","delta"],results)
    assert all(r[5]>0 for r in results)
    print(len(results), "ordered pairs,",sum(r[-1]<0 for r in results),"decreases")
    assert all(r[-1]>=0 for r in results)


if __name__=="__main__":
    check(sys.argv[1])
