"""Verify the published S tables and recompute headline results without private inputs."""
from pathlib import Path
from collections import defaultdict
import csv,hashlib,gzip,math
from install_s import cache_table
HERE=Path(__file__).resolve().parent
OUT=HERE/'results'
ORDER=['1234567','7654321','1357246','6427531','1324657','7564231']
def read(name):
    path=OUT/name
    with (gzip.open if path.suffix=='.gz' else open)(path,'rt',encoding='utf8') as f:
        return list(csv.DictReader(f,delimiter='\t'))
def table(path):
    with gzip.open(path,'rt') as f:rows=[s.split() for s in f]
    t={r[0]:r for r in rows}
    assert len(rows)==len(t)==6238
    return t
def main():
    path=OUT/'charts-v53s.tsv.gz'
    r=table(HERE.parent/'balance/results/charts-v53r.tsv.gz');s=table(path)
    assert list(r)==list(s)
    layout=read('layout_summary.tsv.gz')
    d={row['md5']:row for row in layout}
    assert len(layout)==len(d)==2835
    assert sum(v[-1]=='timed' for v in s.values())==2640
    for k,v in s.items():
        assert len(v)==15 and v[:12]==r[k][:12] and v[-1]==r[k][-1]
        assert all(math.isfinite(float(x)) for x in v[1:-1])
        if k not in d:assert v==r[k] and v[-1]=='summary'
        else:
            for model,t in [('R',r),('S',s)]:
                assert [float(d[k][model+'_'+a]) for a in ['hard','easy']]==list(map(float,t[k][12:14]))
    assert {k for k,v in d.items() if float(v['S_easy'])>float(v['S_hard'])}=={v['md5'] for v in read('inversions.tsv')}
    devices=['kb','controller']
    allkeys={(k,dev,order) for k in d for dev in devices for order in ORDER}
    for row in read('layouts.tsv.gz'):
        k,dev,o=[row.pop(c) for c in ('md5','device','order')]
        allkeys.remove((k,dev,o))
        assert all(math.isfinite(float(x)) and float(x)>=0 for x in row.values())
        assert abs(float(d[k][dev+'_'+o])-float(row['effort_fourth']))<.000056
    assert not allkeys
    other=read('panel.tsv')
    panel={q for r0 in other for q in r0.values()}
    assert len(panel)==48 and not panel.intersection(ORDER) and all(x[::-1] in panel and sorted(x)==list('1234567') for x in panel)
    keys={(k,dev) for k in d for dev in devices}
    for row in read('reserve.tsv.gz'):
        k=row['md5'];dev=row['device'];keys.remove((k,dev))
        assert row['low48'] in panel and row['high48'] in panel
        assert abs(float(row['span6_pct'])-float(d[k][dev+'_span_pct']))<.000056
        assert abs(float(row['mean6'])-sum(float(d[k][dev+'_'+o]) for o in ORDER)/6)<.000056
    assert not keys
    cases=defaultdict(list);n=0
    for row in read('total.tsv'):
        group=cases[row['case']]
        if float(row['TOTAL'])<50:assert float(row['EASY'])==-1
        if group:
            last=group[-1];n+=1
            assert float(row['TOTAL'])>float(last['TOTAL'])
            assert float(last['TOTAL'])<50 or float(row['EASY'])<=float(last['EASY'])
            assert float(row['HARD'])<=float(last['HARD'])
            if row['poor']==last['poor']:assert row['HARD']==last['HARD']
        group.append(row)
    assert n==1401
    controls=read('controls.tsv');by=defaultdict(list);speed=defaultdict(list)
    for row in controls:
        name=row['case'];by[name].append(row)
        if '_' in name:
            p,bpm=name.split('_')
            speed[p,row['order']].append((int(bpm),*[float(row[c]) for c in ['JACK','CHORD','kb','controller']]))
        else:
            for dev in devices:assert abs(float(row[dev])-float(d[name][dev+'_'+row['order']]))<.00006
    assert len(controls)==582 and len(speed)==78
    for group in by.values():
        assert [r['order'] for r in group]==ORDER and len({(r['heads'],r['TOTAL']) for r in group})==1
    for (p,o),group in speed.items():
        assert len(group)==7
        for left,right in zip(group,group[1:]):assert all(x<=y+1.e-8 for x,y in zip(left,right))
        if p=='jack':assert group[-1][1]>group[0][1]>0.
        if p=='chord':assert group[-1][2]>group[0][2]>0.
    for row in read('lamp_errors.tsv'):
        if row['outside_group']!='all':continue
        cols={'EASY':['easy'],'HARD':['hard'],'HARD-EASY':['hard','easy']}[row['lamp']]
        group=[a for a in layout if a['development']=='0' and all(a['reference_'+c]!='NA' for c in cols)]
        assert len(group)==int(row['n'])
        for model in ['R','S']:
            def value(a,prefix):
                return sum((1-2*j)*round(100*float(a[prefix+'_'+c])) for j,c in enumerate(cols))
            err=[abs(value(a,model)-value(a,'reference')) for a in group]
            assert round(sum(err)/len(err)/100,5)==float(row[model+'_mae'])
            if len(cols)==1:
                assert sum(e<(30 if value(a,'reference')<2500 else 20) and value(a,'reference')<=2800
                           for a,e in zip(group,err))==int(row[model+'_strict'])
    print('6238 charts, 34020 motion profiles, 48 reserve permutations, 582 decoder rows, 1401 TOTAL steps')
    print(cache_table(),hashlib.sha256(gzip.decompress(path.read_bytes())).hexdigest())
if __name__=='__main__':main()
