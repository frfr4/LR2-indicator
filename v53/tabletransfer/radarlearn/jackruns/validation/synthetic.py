"""정해 둔 재타/BPM/LN 대조의 실제 군 길이와 S·동결 후보 원점수를 비교한다."""
import csv
import io
import json
from pathlib import Path
import argparse
import subprocess

from controls import FREQUENCIES, LENGTHS


def parse(text):
    return list(csv.DictReader(io.StringIO(text),delimiter='\t'))


def chart_rows(exe,paths,speed):
    text=subprocess.check_output([exe,'--chart',str(speed),*paths],text=True)
    return {r['md5']:r for r in parse(text)}


def check(work):
    run=work/'validation'
    controls=run/'controls'
    cases=json.loads((controls/'cases.json').read_bytes())
    keys=sorted({r['md5'] for r in cases})
    paths=[controls/'charts'/(k+'.bms') for k in keys]
    raw=parse(subprocess.check_output([run/'raw'],input=''.join(str(p)+'\n' for p in paths),text=True))
    s={r['md5']:[float(r[k]) for k in ('slow','base','fast')] for r in raw}
    if set(s)!=set(keys):
        raise ValueError('합성 S 누락')
    measured=[]
    all_scores={}
    for i,speed in enumerate((.98,1.,1.02)):
        features=chart_rows(work/'extract',paths,speed)
        measured.append(features)
        stream=io.StringIO()
        w=csv.DictWriter(stream,fieldnames=[*next(iter(features.values())),'S_JACK_RAW'],delimiter='\t',lineterminator='\n')
        w.writeheader()
        for k,r in features.items():
            w.writerow(dict(r,S_JACK_RAW=s[k][i]))
        priced=parse(subprocess.check_output([work/'model/price',work/'model/coefficients.tsv'],
                                              input=stream.getvalue(),text=True))
        all_scores[i]={r['md5']:float(r['JACK_raw']) for r in priced}
    policy={}
    casedict={r['name']:r for r in cases}
    for r in cases:
        k=r['md5']
        feat=measured[1][k]
        actual=[int(feat[f'{name}_count']) for name in ('run2','run3','run4','run5p')]
        if r['kind']=='altbursts':
            expected=[0,0,0,0]
            expected[r['n']-2]=10
            assert actual==expected
            policy[r['name']]={'groups_2_3_4_5plus':actual}
        elif r['kind'] in ('anchor_sparse','anchor_every'):
            text=subprocess.check_output([work/'extract','--detail',controls/'charts'/(k+'.bms')],text=True)
            detail=[d for d in parse(text) if d['lane']=='6']
            assert len(detail)==7 and {d['run_hits'] for d in detail}=={'8'}
            policy[r['name']]={'anchor_hits':8,'anchor_intervals':len(detail),'cyclic_intervals':sum(int(d['cyclic']) for d in detail)}
        elif r['kind']=='literal_one':
            assert actual==[0,0,0,0] and int(feat['all_return_intervals'])==0
        elif r['kind'] in ('fixed_blocks','fixed_taps') and r['n']>=2:
            assert actual[min(r['n'],5)-2]==(12 if r['kind']=='fixed_blocks' else 120//r['n'])
            assert sum(actual)==actual[min(r['n'],5)-2]
        for name in ('run2','run3','run4','run5p'):
            assert int(feat[name+'_hits'])==int(feat[name+'_intervals'])+int(feat[name+'_count'])
    for key in ('clock-120','clock-240'):
        assert casedict[key]['key_taps']==8
    left,right=[casedict['clock-'+str(b)]['md5'] for b in (120,240)]
    assert all(abs(s[left][j]-s[right][j])<1e-8 and abs(all_scores[j][left]-all_scores[j][right])<1e-8 for j in range(3))
    record=[]
    for r in cases:
        k=r['md5'];x=measured[1][k]
        record.append(dict(case=r['name'],kind=r['kind'],n=r.get('n',''),hz=r.get('hz',''),
                           heads=x['key_heads'],**{q:x[q+'_count'] for q in ('run2','run3','run4','run5p')},
                           S=s[k][1],candidate=all_scores[1][k],
                           candidate_98=all_scores[0][k],candidate_102=all_scores[2][k]))
    byname={r['case']:r for r in record}
    periods={}
    for kind in ('fixed_blocks','fixed_taps'):
        ranks={}
        for score in ('S','candidate'):
            speed_deltas=[byname[f'{kind}-{n}-{h2}'][score]-byname[f'{kind}-{n}-{h1}'][score]
                          for n in LENGTHS for h1,h2 in zip(FREQUENCIES,FREQUENCIES[1:])]
            length_deltas=[byname[f'{kind}-{n2}-{hz}'][score]-byname[f'{kind}-{n1}-{hz}'][score]
                           for hz in FREQUENCIES for n1,n2 in zip(LENGTHS,LENGTHS[1:])]
            cross=[byname[f'{kind}-{short}-{fast}'][score]-byname[f'{kind}-{long}-{slow}'][score]
                   for short in (2,3) for fast in (20,24,30) for long in (4,5) for slow in (4,6)]
            ranks[score]=dict(faster_lower=sum(v<0 for v in speed_deltas),faster_pairs=len(speed_deltas),
                              longer_lower=sum(v<0 for v in length_deltas),longer_pairs=len(length_deltas),
                              fast_short_higher_than_slow_long=sum(v>0 for v in cross),
                              cross_pairs=len(cross),min_cross=min(cross),max_cross=max(cross))
        periods[kind]=ranks
    result={'named_cases':len(cases),'unique_bms':len(keys),'readout_checks':policy,'timing_notation_equal':True,
            'raw_speed_pairs':len(keys)*2,'raw_speed_decreases':sum(all_scores[j+1][k]<all_scores[j][k] for k in keys for j in (0,1)),
            'comparisons':periods,'cases':record}
    p=run/'synthetic.json'
    p.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print({k:v for k,v in result.items() if k not in ('cases','readout_checks')})


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('work',type=Path)
    check(a.parse_args().work.resolve())
