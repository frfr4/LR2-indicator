"""Offline certification of Q tables. Needs only the Python standard library."""
from pathlib import Path
import csv,gzip,hashlib,math
from collections import defaultdict
from install_q import cache_table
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
    q=table(OUT/'charts-v53q.tsv.gz');p=table(HERE.parent/'cadence/results/charts-v53p.tsv.gz')
    assert list(q)==list(p) and sum(r[-1]=='timed' for r in q.values())==2640
    for k,r in q.items():
        assert len(r)==15 and r[:4]==p[k][:4] and r[6:12]==p[k][6:12] and r[-1]==p[k][-1]
        assert all(math.isfinite(float(v)) for v in r[1:-1])
    clocks=read(OUT/'tempo.tsv.gz');raw=read(OUT/'redecoded.tsv.gz')
    assert len(clocks)==len(raw)==len({r['md5'] for r in clocks})==2835
    for row,other in zip(clocks,raw):
        k=row['md5'];assert k==other['md5']
        for a,name in [(4,'JACK'),(5,'CHORD')]:
            for scores in [[float(row[f'Q_{s}_{name}']) for s in (98,100,102)],
                           [float(other[f'{s}_{name.lower()}']) for s in (98,100,102)]]:
                assert 0<=scores[0]<=scores[1]<=scores[2]
                assert abs(scores[1]-float(q[k][a]))<=.005001
    lamps=read(OUT/'lamps.tsv.gz');assert [r['md5'] for r in lamps]==list(q)
    for r in lamps:
        entry=q[r['md5']]
        assert float(entry[12])==float(r['Q_hard']) and float(entry[13])==float(r['Q_easy'])
        if int(r['TOTAL'])<50:assert float(entry[13])==-1.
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
    assert len(read(OUT/'reversals.tsv'))==4
    print('2,835 onset charts, 6,238 lamp rows, 1,401 TOTAL comparisons',cache_table())
    print('uncompressed',hashlib.sha256(gzip.decompress((OUT/'charts-v53q.tsv.gz').read_bytes())).hexdigest())
if __name__=='__main__':main()
