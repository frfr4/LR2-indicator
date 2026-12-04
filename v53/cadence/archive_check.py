"""Check the committed data and P regression claims with Python's standard library."""
from pathlib import Path
import csv,gzip,hashlib,collections,math
from install_p import cache_table
OUT=Path(__file__).resolve().parent/'results'
def read(name):
    p=OUT/name
    with (gzip.open if name.endswith('.gz') else open)(p,'rt',encoding='utf8') as f:
        return list(csv.DictReader(f,delimiter='\t'))
def main():
    assert cache_table()=='radar_v53p_0b0584475fa45f0b_chart'
    def unpack(path):
        body=gzip.decompress(path.read_bytes())
        rows=[row.split('\t') for row in body.decode().splitlines()]
        assert len(rows)==len(set(r[0] for r in rows))==6238
        assert all(len(r)==15 and all(math.isfinite(float(s)) and float(s)>=0 for s in r[1:9]) for r in rows)
        return body,{r[0]:r for r in rows}
    _,o=unpack(OUT.parents[1]/'returns/results/charts-v53o.tsv.gz')
    data,p=unpack(OUT/'charts-v53p.tsv.gz')
    assert hashlib.sha256(data).hexdigest()=='8a2badb4acfa3fc5625249de859d306959ad605de581d47257e7390196e2196f'
    assert list(o)==list(p) and sum(r[-1]=='timed' for r in p.values())==2640
    full=read('all.tsv.gz')
    assert [r['md5'] for r in full]==[k for k in o if o[k][-1]=='timed']
    for k in o:
        a,b=o[k],p[k]
        assert a[9:-1]==b[9:-1] and a[6:9:2]==b[6:9:2]
        if a[-1]=='summary':assert a==b
    axes='NOTES TECH DELAY JACK CHORD STAMINA SCRATCH SOF-LAN'.split()
    for r in full:
        for version,table in [('O',o),('P',p)]:
            v=[float(r[version+'_'+a]) for a in axes]
            assert v==list(map(float,table[r['md5']][1:9]))
            if r['HARD'] and float(r['HARD'])<6:
                assert r['O_top6']==r['P_top6']
                assert max(axes,key=lambda a:float(r['O_'+a]))==max(axes,key=lambda a:float(r['P_'+a]))
    assert sum(int(r['fit']) for r in full)==808
    assert len(read('changes.tsv'))==104
    assert len({r['md5'] for r in read('neighbours.tsv')})==50
    assert len(read('examples.tsv'))==len(read('screens.tsv'))==18
    assert len(read('contributions.tsv'))==2835
    for v,counts in [('O',(13,2,3)),('P',(4,0,2))]:
        falls=collections.Counter(r['axis'] for r in read('reversals.tsv') if float(r[v+'_min_delta'])<0)
        assert tuple(falls[k] for k in ('JACK','CHORD','keyboard_max'))==counts
    sweep=read('sweep.tsv')
    assert len(sweep)==1638
    curves=collections.defaultdict(list)
    for r in sweep:
        kind,b,t=r['pattern'],int(r['bpm16']),r['requested_seconds_or_test']
        j,c=float(r['P_JACK']),float(r['P_CHORD'])
        if kind=='separate':assert j==c==0
        if t=='same_count':base=(j,c)
        if t=='double_header':assert base==(j,c)
        if kind=='separate' or t=='double_header':continue
        val=j if kind=='jack' else c
        if t!='same_count':curves[kind,b].append(val)
        curves[kind,t].append(val)
    steps=[b-a for v in curves.values() for a,b in zip(v,v[1:])]
    assert len(steps)==2250 and min(steps)>0
    embedded=read('embedded.tsv')
    assert len(embedded)==1080
    last={}
    for r in embedded:
        k=r['pattern'],r['bpm16'],r['placement']
        x=float(r['P'])
        assert x>last.get(k,0)
        last[k]=x
        if k[-1]=='split':assert x<last[k[:2]+('early',)]
    print('6238 rows, 2835 clock replays, 50 neighbours, 2250 ordered controls and 1080 embedded tests OK')
if __name__=='__main__':main()
