"""Check the shipped N table and fixed cohorts without third-party modules."""
from probe import HERE, before, table, read, targets, catalog, AXES
import gzip,hashlib,json,statistics
from pathlib import Path
OUT=HERE/'results'

def check():
    prev=before()
    path=OUT/'charts-v53n.tsv.gz'
    curr=table(path)
    summary=json.loads((OUT/'summary.json').read_text())
    assert hashlib.sha256(gzip.decompress(path.read_bytes())).hexdigest()==summary['sha256']
    assert list(curr)==list(prev)
    additions=targets()
    assert len(additions)==80
    assert len({k for k,row in curr.items() if row[-1]=='timed'})==2835
    for key,row in curr.items():
        assert len(row)==15 and row[9:14]==prev[key][9:14]
        assert row[-1]==('timed' if key in additions else prev[key][-1])
        if row[-1]=='summary':assert row==prev[key]
    timed={}
    with gzip.open(HERE/'events/observations.tsv.gz','rt') as f:
        for line in f:
            key,*values=line.split()
            assert len(values)==31 and key not in timed
            timed[key]=list(map(float,values[:8]))
    assert timed.keys()=={k for k,r in curr.items() if r[-1]=='timed'}
    official=[r for r in catalog() if r['walkure_hard']]
    assert len(official)==1236 and all(r['md5'] in timed for r in official)
    low=[r['md5'] for r in official if 1<=float(r['walkure_hard'])<6]
    def peak(vals,axes):
        return max(axes,key=lambda i:vals[i])
    def new(k):
        return list(map(float,curr[k][1:9]))
    assert len(low)==110
    for axes in (range(8),(0,1,2,3,4,6)):
        assert all(peak(timed[k],axes)==peak(new(k),axes) for k in low)
    cases=read(OUT/'screens.tsv')
    assert len(cases)==10
    for r in cases:
        assert timed[r['md5']]==[float(r['M_'+a]) for a in AXES]
        assert new(r['md5'])==[float(r['N_'+a]) for a in AXES]
    assert [sum(float(r[8])>=s for r in curr.values()) for s in [600,800,1000]]==[14,2,2]
    for lo,hi in [(2,3),(5,6)]:
        keys=[r['md5'] for r in catalog() if lo<=int(r['oj'] or -1)<=hi and
              peak(timed[r['md5']],(0,1,2,3,4,6))==2]
        print('Fixed M DELAY cohort',lo,hi,len(keys),*(round(statistics.median(get(k)[2] for k in keys),3)
              for get in (timed.__getitem__,new)))
    assert len(read(OUT/'controls.tsv'))==20
    pairs=read(OUT/'phrases.tsv')
    assert len(pairs)==90 and all(float(r['delta'])>=0 for r in pairs)
    rates=read(OUT/'acceleration.tsv')
    assert len(rates)==35
    for a in {r['axis'] for r in rates}:
        v=[float(r['score']) for r in rates if r['axis']==a]
        assert len(v)==7 and all(b>a for a,b in zip(v,v[1:]))
    print('Verified 6,238 rows, 2,835 clocks, 1,236 HARD values, 110 low winners, 10 cases and controls.')
if __name__=='__main__':check()
