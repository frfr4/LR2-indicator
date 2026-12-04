"""Offline certification of R tables. Needs only the Python standard library."""
from pathlib import Path
import csv,gzip,hashlib,math
from collections import defaultdict
from install_r import cache_table
HERE=Path(__file__).resolve().parent
OUT=HERE/'results'
def read(path):
    with (gzip.open if path.suffix=='.gz' else open)(path,'rt',encoding='utf8') as f:
        return list(csv.DictReader(f,delimiter='\t'))
def table(path):
    with gzip.open(path,'rt',encoding='utf8') as f:
        rows=[r.split() for r in f]
    t={r[0]:r for r in rows}
    assert len(rows)==len(t)==6238
    return t
def main():
    q=table(HERE.parent/'tempo/results/charts-v53q.tsv.gz')
    r=table(OUT/'charts-v53r.tsv.gz')
    assert list(q)==list(r) and sum(row[-1]=='timed' for row in r.values())==2640
    names='NOTES TECH DELAY JACK CHORD STAMINA SCRATCH SOF-LAN'.split()
    axes=read(OUT/'axes.tsv.gz')
    keys={a['md5'] for a in axes}
    assert len(axes)==len(keys)==2835
    for key,row in r.items():
        assert len(row)==15 and row[9:12]==q[key][9:12] and row[-1]==q[key][-1]
        assert all(math.isfinite(float(v)) for v in row[1:-1])
        if key not in keys:assert row[1:9]==q[key][1:9] and row[-1]=='summary'
    for row in axes:
        for ver,t in [('Q',q),('R',r)]:
            assert [float(row[ver+'_'+a]) for a in names]==list(map(float,t[row['md5']][1:9]))
    speed=read(OUT/'speed.tsv.gz')
    assert [s['md5'] for s in speed]==[a['md5'] for a in axes]
    for row in speed:
        for i,a in [(4,'JACK'),(5,'CHORD')]:
            for source in ('native','redecoded','integral'):
                v=[float(row[f'{source}_{k}_{a}']) for k in (98,100,102)]
                assert 0<=v[0]<=v[1]<=v[2]
                assert abs(float(r[row['md5']][i])-v[1])<.00505
    lamps=read(OUT/'lamps.tsv.gz')
    assert [row['md5'] for row in lamps]==list(r)
    for row in lamps:
        for ver,t in [('Q',q),('R',r)]:
            assert [float(row[ver+'_'+a]) for a in ('hard','easy')]==list(map(float,t[row['md5']][12:14]))
        if int(row['TOTAL'])<50:assert float(row['R_easy'])==-1.
    # Independent check of the displayed two-decimal errors, including sign.
    for metric in read(OUT/'lamp_errors.tsv'):
        if metric['sample']!='outside':continue
        def value(row,model):
            cents=lambda a:round(100*float(row[model+'_'+a]))
            if metric['lamp']=='HARD-EASY':return cents('hard')-cents('easy')
            return cents(metric['lamp'].lower())
        truth='reference_easy' if metric['lamp']=='EASY' else 'reference_hard'
        keep=[v for v in lamps if v['gauge_fit_group']=='0' and v[truth]!='NA']
        assert len(keep)==int(metric['n'])
        for ver in ('Q','R'):
            e=[abs(value(v,ver)-value(v,'reference')) for v in keep]
            assert abs(sum(e)/(100*len(e))-float(metric[ver+'_MAE']))<.0000051
    movement=read(OUT/'movement.tsv')
    assert len(movement)==168 and all(sum(v['axis']==a for v in movement)==21 for a in names)
    assert all(float(v['R_after'])>float(v['R_before']) for v in movement)
    cases=defaultdict(list)
    for r in read(OUT/'total.tsv'):cases[r['case']].append(r)
    assert len(cases)==26 and sum(len(x)-1 for x in cases.values())==1401
    for seq in cases.values():
        for a,b in zip(seq,seq[1:]):
            assert int(a['TOTAL'])<int(b['TOTAL'])
            if int(a['TOTAL'])>=50:assert float(a['EASY'])>=float(b['EASY'])
            assert float(a['HARD'])>=float(b['HARD'])
            if a['poor']==b['poor']:assert a['HARD']==b['HARD']
    assert len(read(OUT/'sweep.tsv'))==1638 and len(read(OUT/'embedded.tsv'))==1080
    sweep=read(OUT/'sweep.tsv')
    data={(v['pattern'],v['bpm16'],v['requested_seconds_or_test']):v for v in sweep}
    assert len(data)==1638
    for (pattern,bpm,test),row in data.items():
        if test=='double_header':
            for axis in ('R_JACK','R_CHORD'):
                assert row[axis]==data[pattern,bpm,'same_count'][axis]
        if pattern=='separate':assert float(row['R_JACK'])==float(row['R_CHORD'])==0.
    for name,n in [('controls',20),('phrases',90),('contacts',80),('acceleration',35),
                   ('examples',18),('field-notes',26),('neighbours',50),('layouts',16),('players',513)]:
        assert len(read(OUT/(name+'.tsv')))==n,name
    print('2,835 onset charts, 6,238 lamp rows, 168 movements, 1,401 TOTAL comparisons',cache_table())
    print('uncompressed',hashlib.sha256(gzip.decompress((OUT/'charts-v53r.tsv.gz').read_bytes())).hexdigest())
if __name__=='__main__':main()
