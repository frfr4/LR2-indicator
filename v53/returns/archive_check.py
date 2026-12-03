"""Check release integrity and N/O invariants using the Python standard library."""
import gzip,hashlib,json
from pathlib import Path
from install_o import HERE,cache_table
from probe import table,read,AXES,catalog
OUT=HERE/'results'

def check():
    path=OUT/'charts-v53o.tsv.gz'
    n=table(HERE.parent/'open/results/charts-v53n.tsv.gz')
    o=table(path)
    s=json.loads((OUT/'summary.json').read_text())
    assert hashlib.sha256(gzip.decompress(path.read_bytes())).hexdigest()==s['sha256']
    assert cache_table()==s['cache'] and list(o)==list(n)
    official={r['md5']:float(r['walkure_hard']) for r in catalog() if r['walkure_hard']}
    assert len(official)==1236
    low={k for k,h in official.items() if h<6}
    assert len(low)==110
    actions=[0,1,2,3,4,6]
    def top(row,axes=actions):
        return max(axes,key=lambda a:float(row[1+a]))
    timed=set();changed=set()
    for k,b in o.items():
        a=n[k]
        assert len(a)==len(b)==15 and a[:4]==b[:4] and a[6:]==b[6:]
        assert b[-1] in ('summary','timed')
        if b[-1]=='summary':assert a==b
        else:timed.add(k)
        if k in low:
            for cols in (actions,range(8)):assert top(a,cols)==top(b,cols)
        if top(a)!=top(b):changed.add(k)
    assert len(timed)==2835 and set(official)<=timed
    assert len(changed)==s['changed_primary']
    assert changed=={r['md5'] for r in read(OUT/'winners.tsv')}
    for f in ('winners','specialists','screens','review'):
        for r in read(OUT/(f+'.tsv')):
            for v,t in [('N',n),('O',o)]:
                row=t[r['md5']]
                assert AXES[top(row)]==r[v+'_primary']
                assert [float(r[v+'_'+a]) for a in AXES]==list(map(float,row[1:9]))
    spec=read(OUT/'specialists.tsv')
    assert len(spec)==47
    for v in ('N','O'):
        assert sum(r[v+'_primary']=='JACK' for r in spec)==s[v]['jack']
    for r in read(OUT/'review.tsv'):
        if r['user_primary'] in ('JACK','CHORD'):assert r['user_primary']==r['O_primary']
    assert len(read(OUT/'controls.tsv'))==20
    pairs=read(OUT/'phrases.tsv')
    assert len(pairs)==90 and all(float(r['delta'])>=0 for r in pairs)
    speed=read(OUT/'acceleration.tsv')
    assert len(speed)==35
    for axis in {r['axis'] for r in speed}:
        values=[float(r['score']) for r in speed if r['axis']==axis]
        assert len(values)==7 and all(a<b for a,b in zip(values,values[1:]))
    assert len(read(OUT/'contacts.tsv'))==80
    assert len(read(OUT/'screens.tsv'))==18
    print('6238 rows, 2835 clocks, 3403 provisional, 6 unchanged axes, 110 low charts, 47 JACK cases and 18 panels verified')
if __name__=='__main__':check()
