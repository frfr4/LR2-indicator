"""st11 하위 추정 사례를 동결된 S 자체의 특징/게이지 항으로 분해한다."""
import argparse
import csv
import json
import math
import statistics
import subprocess
from pathlib import Path
from verify import reading

HIDAMARI='5c02488ed7f347cf9b78398fa8982e69'
PHYSICAL=('motion_duration','motion_heads','motion_scratch_heads','motion_key_hold_seconds',
          'motion_keyboard_fourth_effort','motion_controller_eighth_endurance',
          'motion_sequence_ending_fourth_compound')
GROUPS=('base_motor_neutral_capacity','recovery_local_end_trace','mean_hand','layout_extrema','sequence','actual_gauge')
TERMS=('prior_fraction','s_easy_neutral','s_easy_direct_gauge','s_hard_neutral','s_easy_advantage')


def run(work,exe):
    upper={r['md5']:(int(r['level']),r['title']) for r in json.loads((work/'tables/stella.json').read_text())
           if str(r['level']) in ('11','12')}
    data={r['md5']:r for r in reading(work/'native.tsv') if r['md5'] in upper}
    if data.keys()!=upper.keys() or HIDAMARI not in data: raise ValueError('incomplete upper cohort')
    by_level=[[k for k in data if upper[k][0]==l] for l in (11,12)]
    easy=lambda k:float(data[k]['s_easy'])
    low=sorted(k for k in by_level[0] if easy(k)<=25.5)
    median={}
    for level,keys in zip((11,12),by_level):
        mid=statistics.median(map(easy,keys))
        median[level]=min(keys,key=lambda k:(abs(easy(k)-mid),k))
    means={f:statistics.pstdev(math.log1p(float(data[k][f])) for k in by_level[0]) for f in PHYSICAL}
    def distance(a,b):
        return sum(((math.log1p(float(data[a][f]))-math.log1p(float(data[b][f])))/scale)**2
                   for f,scale in means.items() if scale)
    matched={k:min((j for j in by_level[0] if j not in low),key=lambda j:(distance(k,j),j)) for k in low}
    tags={k:['low_st11'] for k in low}
    for tag,k in [('st11_nearest_median',median[11]),('st12_nearest_median',median[12]),('hidamari',HIDAMARI),
                  *(('st11_motor_matched_control',x) for x in matched.values())]:
        tags.setdefault(k,[]).append(tag)
    references=[(median[11],k) for k in tags if k!=median[11]]
    references+=[(j,k) for k,j in matched.items()]
    references+=[(j,k) for k in low for j in (median[12],HIDAMARI)]
    pairs=list(dict.fromkeys(references))
    def path(k): return work/'charts'/(k+'.bms')
    proc=subprocess.run([exe],input=''.join(str(path(a))+' '+str(path(b))+'\n' for a,b in pairs),
                        text=True,capture_output=True,check=True)
    output={}
    for md,categories in tags.items():
        row=data[md]
        output[md]={'roles':categories,'stella':upper[md][0],'title':upper[md][1],
                    'native':{f:float(row[f]) for f in ('s_easy','s_hard','gauge_total','gauge_gain','gauge_poor',*PHYSICAL)}}
    effects=[]
    for ids,line in zip(pairs,proc.stdout.splitlines(),strict=True):
        a,b,*vals=line.split();v=list(map(float,vals))
        if (a,b)!=ids or len(v)!=13 or abs(v[0]-easy(a))>1e-9 or abs(v[1]-easy(b))>1e-9:
            raise ValueError('C++ differs from direct native')
        output[b]['easy_terms']=dict(zip(TERMS,v[2:7],strict=True))
        effects.append(dict(reference=a,case=b,difference=v[1]-v[0],effects=dict(zip(GROUPS,v[7:],strict=True))))
    return dict(selection={'st11':len(by_level[0]),'st12':len(by_level[1]),'st11_at_or_below_25_5':len(low),
                           'st12_at_or_below_25_5':sum(easy(k)<=25.5 for k in by_level[1]),'matched_features':PHYSICAL},
                cases=output,comparisons=effects)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('work',type=Path);p.add_argument('probe',type=Path)
    args=p.parse_args()
    print(json.dumps(run(args.work,args.probe),ensure_ascii=False,indent=2,sort_keys=True))
