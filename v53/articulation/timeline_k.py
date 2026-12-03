"""Add only missing clocks. Do not re-estimate the archived motion or HARD data."""
from pathlib import Path
import gzip
import hashlib
import subprocess
import sys

import numpy as np
from audit_k import HERE, J, Study, keyed
from clock import align

EVENTS=HERE/"events"


def cohorts(d):
    gaps=np.isin(np.floor(d.hard),[4,6,24])
    assert not np.any(d.timed & gaps)
    extra=d.high & ~d.timed & ~gaps
    assert (gaps.sum(),extra.sum())==(181,752)
    return gaps,extra


def group(md,gap):
    return "gaps" if gap else "sample-"+str(int(md[0],16)//2)


def upper(d):
    # 26.xx is extrapolated independently of the core 1,090 scores.
    use=(d.hard>=26)&(d.hard<27)&(d.players>=1000)&~d.timed&~d.high
    assert use.sum()==6
    return use


def timed(d):
    return d.timed | np.logical_or(*cohorts(d)) | upper(d)


def originals(d):
    changes={md:{} for md in d.events}
    with gzip.open(J.parent/"independent/key-clock.tsv.gz","rt") as src:
        for line in src:
            md,k,delta=line.split()
            changes[md][int(k)]=int(delta)
    for md,full in d.events.items():
        yield md,(align(full,changes[md]),full)


def decode(line):
    md,*data=line.split()
    assert data and len(data)%3==0
    keys,full=[],[]
    t=0
    first=None
    for delta,bits,corr in zip(*[iter(map(int,data))]*3):
        assert 0<bits<256 and delta>=0 and abs(corr)<=1
        t+=delta
        k=bits&127
        full.append((t,k,bits>>7))
        if k:
            if first is None:
                first=t
            keys.append((t-first+corr,k))
        else:
            assert not corr
    return md,(keys,full)


def gathered(d):
    gaps,extra=cohorts(d)
    extrap=upper(d)
    seen=set()
    for file in sorted(EVENTS.glob("*.tsv.gz")):
        with gzip.open(file,"rt") as src:
            for line in src:
                md,clocks=decode(line)
                i=d.index[md]
                assert (extra[i] or gaps[i] or extrap[i]) and md not in seen
                assert file.name==("upper" if extrap[i] else group(md,gaps[i]))+".tsv.gz"
                seen.add(md)
                yield md,clocks
    assert seen=={d.keys[i] for i in np.flatnonzero(gaps|extra|extrap)}


def pack(d,extractor,root,which):
    gaps,extra=cohorts(d)
    need={"gaps":gaps,"sample":extra,"upper":upper(d),"original":d.timed}[which]
    paths=[root/(md+".bms") for md in sorted(d.keys[i] for i in np.flatnonzero(need))]
    for f in paths:
        if hashlib.md5(f.read_bytes()).hexdigest()!=f.stem:
            raise ValueError(f"source checksum mismatch {f}")
    raw=subprocess.check_output([extractor,*paths],text=True)
    parts={}
    old=dict(originals(d))
    for f,row in zip(paths,raw.splitlines(),strict=True):
        md,pair=decode(row)
        assert md==f.stem
        if which=="original":
            assert pair==old[md],md
        else:
            name="upper" if which=="upper" else group(md,which=="gaps")
            parts.setdefault(name,[]).append(row+"\n")
    EVENTS.mkdir(exist_ok=True)
    for name,rows in parts.items():
        (EVENTS/(name+".tsv.gz")).write_bytes(gzip.compress("".join(rows).encode(),mtime=0))
    print(which,len(paths),"verified clocks")


def inputs(d,clocks):
    for md in sorted(clocks,key=d.index.get):
        i=d.index[md]
        keys,full=clocks[md]
        row=[md,d.stats[i]["total"],*d.c.motion[i,21:93],len(keys),
             *(f"{us} {k}" for us,k in keys),len(full),*(f"{us} {k} {s}" for us,k,s in full)]
        yield "\t".join(map(str,row))+"\n"


def measure(d,exe,clocks):
    result=[]
    ids=[]
    ordered=sorted(clocks,key=d.index.get)
    for start in range(0,len(ordered),80):
        batch={md:clocks[md] for md in ordered[start:start+80]}
        raw=subprocess.check_output([Path(exe).resolve()],input="".join(inputs(d,batch)),text=True)
        assert [line.split("\t",1)[0] for line in raw.splitlines()]==list(batch)
        ids.extend(d.index[md] for md in batch)
        result.append(np.array(list(keyed(raw.splitlines()).values()),float))
    return np.asarray(ids),np.concatenate(result).reshape(len(ids),6,-1)


if __name__=="__main__":
    if len(sys.argv)==4:
        pack(Study(),Path(sys.argv[1]).resolve(),Path(sys.argv[2]),sys.argv[3])
    else:
        d=Study()
        print(len(dict(originals(d))),len(dict(gathered(d))))
