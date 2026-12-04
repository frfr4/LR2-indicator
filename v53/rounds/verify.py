"""Audit public round histories and display values without the private training data."""
from install_t import HERE,cache_table
import csv,json,gzip,hashlib,math
from collections import Counter,defaultdict
OUT=HERE/'results'
def read(name):
    path=OUT/name
    with (gzip.open if path.suffix=='.gz' else open)(path,'rt',encoding='utf8') as f:
        return list(csv.DictReader(f,delimiter='\t'))
def charts(path):
    with gzip.open(path,'rt') as f:rows=[line.split() for line in f]
    d={row[0]:row for row in rows}
    assert len(rows)==len(d)==6238
    return d
def histories():
    tr=read('trials.tsv');ax=read('axis_rounds.tsv');g=read('paired_rounds.tsv')
    n=len(read('rounds.tsv'))-1
    assert n>=2 and len(tr)==1+10*n and len(ax)==97 and len(g)==48
    assert Counter(r['round'] for r in tr[1:])=={str(k):10 for k in range(1,n+1)}
    assert Counter(r['round'] for r in ax[1:])=={str(k):8 for k in range(1,13)}
    assert Counter(r['id'][:3] for r in g)=={f'G{k:02d}':6 for k in range(1,9)}
    assert len(set(tuple(list(r.values())[3:19]) for r in tr))==len(tr)
    assert len(set(tuple(list(r.values())[3:10]) for r in g))==len(g)
    assert len(read('confirmation.tsv'))==3*(1+min(n,6))
    assert len(read('partitions.tsv'))==30
    for r in read('partitions.tsv'):
        assert int(r['anchors'])+int(r['validation'])=={'easy':991,'hard':981}[r['lamp']]
    rounds=read('rounds.tsv')
    assert len(rounds)==n+1
    for k,r in enumerate(rounds):
        winner=min(tr[:1+k*10],key=lambda v:float(v['loss']))
        assert r['incumbent']==winner['id'] and r['best_loss']==winner['loss']
    choice=json.loads((OUT/'frozen.json').read_text())
    checks=read('paired_check.tsv')
    def series(name,col):
        vals=[float(row[col]) for row in checks if row['id']==name]
        assert len(vals)==3 and all(math.isfinite(v) for v in vals)
        return vals
    for key in ['loss','easy_mae','hard_mae','gap_mae']:
        assert sum(series(choice['id'],key))<=sum(series('S',key))
    assert not json.loads((OUT/'axis_decision.json').read_text())['accepted']
    print(f'{n} x 10 lamp fits, 8 x 6 recovery fits, 12 x 8 radar fits, selected',choice['id'])
def catalog():
    source=HERE.parent/'fingering/results'
    s=charts(source/'charts-v53s.tsv.gz');t=charts(OUT/'charts-v53t.tsv.gz')
    assert list(s)==list(t)
    records=read('lamps.tsv.gz');by={r['md5']:r for r in records}
    assert len(records)==len(by)==2835
    for key,row in t.items():
        assert len(row)==15 and s[key][:12]==row[:12] and s[key][-1]==row[-1]
        assert all(math.isfinite(float(v)) for v in row[1:-1])
        if key not in by:assert row==s[key] and row[-1]=='summary'
        else:
            for tag,table in [('S',s),('T',t)]:
                assert [float(by[key][tag+'_'+lamp]) for lamp in ['hard','easy']]==list(map(float,table[key][12:14]))
    assert sum(row[-1]=='timed' for row in t.values())==2640
    for row in read('lamp_errors.tsv'):
        if row['outside_group']!='all':continue
        cols={'EASY':['easy'],'HARD':['hard'],'HARD-EASY':['hard','easy']}[row['lamp']]
        group=[a for a in records if a['development']=='0' and all(a['reference_'+c]!='NA' for c in cols)]
        assert len(group)==int(row['n'])
        for model in ['S','T']:
            def value(a,label):
                return sum((1-2*j)*round(100*float(a[label+'_'+c])) for j,c in enumerate(cols))
            err=[abs(value(a,model)-value(a,'reference')) for a in group]
            assert round(sum(err)/len(err)/100,5)==float(row[model+'_mae'])
            if len(cols)==1:
                assert sum(e<(30 if value(a,'reference')<2500 else 20) and value(a,'reference')<=2800
                           for a,e in zip(group,err))==int(row[model+'_strict'])
    assert {k for k,v in by.items() if float(v['T_easy'])>float(v['T_hard'])}=={r['md5'] for r in read('inversions.tsv')}
    print('6238 charts, 2835 clocks, 8 axes unchanged')
    print(cache_table(),hashlib.sha256(gzip.decompress((OUT/'charts-v53t.tsv.gz').read_bytes())).hexdigest())
def controls():
    by=defaultdict(list);n=0
    for row in read('total.tsv'):
        prior=by[row['case']]
        if float(row['TOTAL'])<50:assert float(row['EASY'])==-1.
        if prior:
            last=prior[-1];n+=1
            assert float(last['TOTAL'])<float(row['TOTAL'])
            assert float(last['TOTAL'])<50 or float(last['EASY'])>=float(row['EASY'])
            assert float(last['HARD'])>=float(row['HARD'])
            if last['poor']==row['poor']:assert row['HARD']==last['HARD']
        prior.append(row)
    assert n==1401
    old=read('../../fingering/results/controls.tsv');new=read('controls.tsv')
    assert len(new)==len(old)==582
    for s,t in zip(old,new):
        assert all(s[k]==t[k] for k in s if not k.startswith('S_'))
        assert all(math.isfinite(float(t['T_'+key])) for key in ['easy','hard'])
    print('1401 adjacent TOTAL tests, 582 native layout controls')
if __name__=='__main__':histories();catalog();controls()
