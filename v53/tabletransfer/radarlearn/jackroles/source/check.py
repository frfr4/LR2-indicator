"""동결 후보의 합성 동작, 원본 차분 분포 및 극단 오차의 실제 타건 간격을 확인한다."""
import argparse
import csv
import json
from pathlib import Path
from statistics import median
import subprocess
from urllib.parse import parse_qs,urlparse
from run import HERE,read,calc,sha,AXES,input_paths


def quant(values):
    v=sorted(values)
    return {'median':median(v),'q95':v[round(.95*(len(v)-1))],'max':v[-1]}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('private',type=Path)
    ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args()
    p=args.private.resolve();w=p/'jackroles-20261204';src=w/'source';val=w/'validation'
    raw={r['md5']:r for r in read(w/'baseline/raw-s.tsv')}
    cand={r['md5']:r for r in read(src/'predictions.tsv')}
    assert sha(src/'predictions.tsv')==json.loads((src/'frozen.json').read_text())['predictions_sha256']
    axes=['TECH','JACK','CHORD']
    out={'population':len(cand),'raw_distributions':{}}
    for a in axes:
        out['raw_distributions'][a]={}
        for name,vals in [('S',[float(r[a.lower()+'_raw']) for r in raw.values()]),
                          ('source',[float(r[a]) for r in cand.values()])]:
            out['raw_distributions'][a][name]=quant(vals)
    case_ids=json.loads((val/'cases.json').read_bytes())
    paths={r['md5']:val/'charts'/(r['md5']+'.bms') for r in case_ids}
    inputs=input_paths(p)
    original_paths=''.join(str(inputs[k])+'\n' for k in sorted(inputs))
    synthetic_paths=''.join(str(paths[k])+'\n' for k in sorted(paths))
    unit=subprocess.check_output([src/'measure','--units'],text=True).split()[0]
    out['six_layout_speed']={}
    for key,data in [('real',original_paths),('synthetic',synthetic_paths)]:
        dest=src/('sweep-'+key+'.tsv')
        if not dest.exists() or not dest.read_text().strip():
            dest.write_text(subprocess.check_output([src/'sweep',unit],input=data,text=True))
        a,b,c,d,e=dest.read_text().split()
        out['six_layout_speed'][key]=dict(charts=int(a),pairs=int(b),ties=int(c),declines=int(d),max_layout_jack_delta=float(e))
    samples={r['md5']:r for r in calc(src/'measure',paths)}
    synbase={r['md5']:r for r in read(val/'synthetic-native.tsv')}
    out['controls']={}
    for x in case_ids:
        name=x['case']
        if not name.endswith('-12'):
            continue
        k=x['md5'];r=samples[k]
        out['controls'][name]={a:float(r[a]) for a in ('short_cost','jack','chord')}
        out['controls'][name]['s_displayed']={a:float(synbase[k]['axis_'+a.lower()]) for a in axes}
    for name in ('handoff2-12','handoff3-12','solo_trill-12','disjoint-12','one_tap-12'):
        assert out['controls'][name]['jack']==0
    assert out['controls']['solo_long-12']['jack']>0
    assert out['controls']['fixed_chord-12']['chord']>out['controls']['disjoint-12']['chord']>0
    rows={}
    panel=HERE.parents[2]/'blind30/blind.csv'
    with panel.open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            no=int(r['번호'])
            if no in (12,14,16,18,22,23,25):
                k=parse_qs(urlparse(r['채보 보기']).query)['md5'][0]
                rows[no]=dict(S={a:float(raw[k][a.lower()+'_raw']) for a in axes},source={a:float(cand[k][a]) for a in axes})
    out['separately_observed_charts']=rows
    top=max(inputs,key=lambda k:float(cand[k]['CHORD']))
    events=json.loads(subprocess.check_output([p/'identifiability-events/extract',inputs[top]]))
    t=[(r[0],r[1]&127) for r in events['edges'] if r[1]&127]
    delta,i=min((b[0]-a[0],i) for i,(a,b) in enumerate(zip(t,t[1:])) if b[1].bit_count()>=2)
    out['largest_chord_diagnostic']={'source_score':float(cand[top]['CHORD']),'eligible_min_gap_s':delta,
                                     'left_keys':t[i][1],'right_keys':t[i+1][1],'head_rows':len(t)}
    args.out.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    main()
