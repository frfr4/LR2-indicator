"""사후 시계 단위 진단. 엄격 train, 이미 관찰한 최대 1개와 합성 차분만 계산한다."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from run import read,save,sha,calc,input_paths
from statistics import median


def stats(seq):
    s=sorted(seq)
    return {'median':median(s),'p95':s[round(.95*(len(s)-1))],'max':s[-1]}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('private',type=Path)
    ap.add_argument('--out',type=Path,required=True)
    x=ap.parse_args()
    p=x.private.resolve();data=p/'radarlearn-20261204/data';work=p/'jackroles-20261204';v1=work/'source';v2=work/'source-v2'
    allowed,border=runpy.run_path(str(HERE.parents[2]/'matched/collect.py'))['boundary'](data)
    assert len(allowed)==2067
    refs=json.loads((v1/'frozen.json').read_text())
    raw=read(v1/'costs.tsv')
    assert sha(v1/'costs.tsv')==refs['costs_sha256']
    worst=max(raw,key=lambda r:float(r['chord']))['md5']
    paths=input_paths(p)
    requested=set(allowed)|{worst}
    def compute(mapped):
        for md,path in mapped.items():
            assert hashlib.md5(path.read_bytes()).hexdigest()==md
        s=subprocess.check_output([v2/'chord',str(refs['native_reference_cost_per_hz']['CHORD'])],text=True,
                                  input=''.join(str(path)+'\n' for path in mapped.values()))
        rows=list(csv.DictReader(io.StringIO(s),delimiter='\t'))
        assert [r['md5'] for r in rows]==list(mapped)
        return {r['md5']:float(r['chord']) for r in rows}
    now=compute({k:paths[k] for k in sorted(requested)})
    old={r['md5']:float(r['chord']) for r in raw if r['md5'] in requested}
    base={r['md5']:float(r['chord_raw']) for r in read(work/'baseline/raw-s.tsv') if r['md5'] in requested}
    save(v2/'train.tsv',[dict(md5=k,s=base[k],v1=old[k],v2=now[k]) for k in sorted(allowed)])
    out={'protocol':'fixed price, source-v1 CHORD gap diagnostic','fits':0,'strict_train':len(allowed),
         'families':border['training_families_after_crosswalk'],'source_sha256':sha(HERE/'chord.cpp'),
         'train_sha256':sha(v2/'train.tsv'),'train_chord':{k:stats(scores[i] for i in allowed) for k,scores in
         [('S',base),('source_v1',old),('source_v2',now)]},
         'diagnostic_previously_seen':{'in_train':worst in allowed,'s':base[worst],'v1':old[worst],'v2':now[worst]}}
    controls=runpy.run_path(str(HERE.parents[2]/'jackruns/validation/controls.py'))
    enc=controls['encode'];keys=controls['CHANNEL']
    folder=v2/'synthetic';folder.mkdir(exist_ok=True)
    cases={}
    def add(tag,events):
        raw=enc(events,120);md=hashlib.md5(raw).hexdigest();f=folder/(md+'.bms')
        if not f.exists(): f.write_bytes(raw)
        else: assert f.read_bytes()==raw
        cases[tag]=(md,f)
    for offset in (1,2,4,20):
        events=[]
        for i in range(60):
            t=480+80*i
            events.extend([(t,keys[0]),(t,keys[1]),(t-offset,keys[4])])
        add('unrelated_before_'+str(offset)+'_ticks',events)
    for hits in (2,3):
        for hz in (12,24):
            for rest in (.5,1.):
                events=[]
                tick=480
                for _ in range(20):
                    for j in range(hits):
                        events.append((tick+j*(480//hz),keys[0]))
                    tick+=(hits-1)*(480//hz)+round(rest*480)
                add(f'isolated_{hits}_{hz}hz_rest_{rest}',events)
    common=json.loads((work/'validation/cases.json').read_text())
    for z in common:
        if z['case'] in ('fixed_chord-12','blocks4-12','rotate_common-12','disjoint-12','solo_long-12','handoff2-12','handoff3-12'):
            k=z['md5'];cases[z['case']]=k,work/'validation/charts'/(k+'.bms')
    save(v2/'synthetic-manifest.tsv',[dict(case=name,md5=k,path=str(f)) for name,(k,f) in cases.items()])
    specific={k:f for k,f in cases.values()}
    older={r['md5']:r for r in calc(v1/'measure',specific)}
    newer=compute(specific)
    out['synthetic']={tag:{'chord_v1':float(older[k]['chord']),'chord_v2':newer[k],
                            'unchanged_jack':float(older[k]['jack']),'unchanged_tech_cost':float(older[k]['short_cost'])}
                      for tag,(k,_) in cases.items()}
    c=out['synthetic']
    response=[c[f'unrelated_before_{n}_ticks']['chord_v2'] for n in (1,2,4,20)]
    assert max(response)-min(response)<1.e-8
    assert c['fixed_chord-12']['chord_v1']==c['fixed_chord-12']['chord_v2']
    x.out.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    main()
