"""정답을 읽지 않고 실제 시계 가속·같은 레인 연속 4타의 국소 근거를 검사한다."""
import argparse
import csv
import io
import json
from pathlib import Path
import subprocess
import tempfile
from extract import HERE, input_paths, digest


def records(path):
    with path.open() as f:
        return list(csv.DictReader(f, delimiter='\t'))


def controls(exe):
    tests = [
        ('direct', [1]*4, [0,1,2,3], [1,0,0,0]),
        ('alternating_pairs', [1,1,2,2]*3, list(range(12)), [0,0,0,0]),
        ('alternating_triples', [1,1,1,2,2,2]*3, list(range(18)), [0,0,0,0]),
        ('varying_accompaniment', [1,2,1,4,1,8,1], list(range(7)), [0,1,0,0]),
        ('trill', [1,2]*4, list(range(8)), [0,0,2,0]),
        ('disjoint_chord_trill', [3,12]*4, list(range(8)), [0,0,4,0]),
        ('irregular_return', [1,2,1,4,1,8,1], [0,1,2,2.5,3.5,4.5,5.5], [0,0,0,1]),
    ]
    checked = 0
    for name,masks,points,expected in tests:
        for scale in (.03,.1,.5,1.5):
            for tempo in (1.,2.):
                data=''.join(f'{t*scale:.17g} {t*tempo:.17g} 0 {mask}\n' for t,mask in zip(points,masks,strict=True))
                result=subprocess.check_output([exe,'--rows'],input=data,text=True)
                found=next(csv.DictReader(io.StringIO(result),delimiter='\t'))
                assert list(map(int,list(found.values())[1:]))==expected,(name,found)
                checked+=1
    return checked


def run_table(exe,args,paths,output):
    with tempfile.NamedTemporaryFile(mode='w',dir=output.parent,delete=False) as f:
        tmp=Path(f.name)
        try:
            subprocess.run([exe,*args],input=''.join(str(paths[k])+'\n' for k in sorted(paths)),stdout=f,text=True,check=True)
            f.flush()
            data=records(tmp)
            if [x['md5'] for x in data]!=sorted(paths):
                raise ValueError('원본 ID 누락 또는 행 순서 변경')
            tmp.replace(output)
        finally:
            tmp.unlink(missing_ok=True)
    return data


def audit(private):
    dest=private/'jackruns-20261204'
    paths=input_paths(private)
    tests=controls(dest/'evidence')
    raw=run_table(dest/'extract',['--verify-clocks'],paths,dest/'native-clock-check.tsv')
    speed=dict(rows=len(raw),count_or_topology_change=sum(int(x['count_or_topology_changes'])>0 for x in raw),
               negative_rate_gain=sum(float(x['min_speed_gain'])<0 for x in raw),
               max_relative_dose_difference=max(float(x['max_relative_dose_difference']) for x in raw))
    if speed['count_or_topology_change'] or speed['negative_rate_gain'] or speed['max_relative_dose_difference']>1.e-8:
        raise ValueError('독립 실제 시계 검산 실패')
    data=run_table(dest/'evidence',[],paths,dest/'four-hit-evidence.tsv')
    with (HERE.parents[1]/'blind30/v53s.csv').open(encoding='utf-8-sig') as f:
        examples={r['MD5']:int(r['번호']) for r in csv.DictReader(f) if r['번호'] in ('22','23')}
    fields=list(data[0])[1:]
    keyed={x['md5']:{c:int(x[c]) for c in fields} for x in data}
    chart_count={c:sum(v[c]>0 for v in keyed.values()) for c in fields}
    windows={c:sum(v[c] for v in keyed.values()) for c in fields}
    sure=sum(bool(v['direct']+v['regular_accompaniment']) for v in keyed.values())
    sums={k:sum(v.values()) for k,v in keyed.items()}
    runs={r['md5']:r for r in records(dest/'features.tsv')}
    # A chain of n heads has exactly n-3 four-hit windows, including overlaps.
    for k,r in runs.items():
        assert sums[k]==int(r['run4_count'])+int(r['run5p_hits'])-3*int(r['run5p_count'])
    out=dict(speed=speed,cases={examples[k]:keyed[k] for k in examples},windows=windows,
             charts=chart_count,any_direct_or_regular=sure,any_four=sum(v>0 for v in sums.values()),
             any_unconfirmed_no_confirmed=sum(bool(v['unconfirmed']) and not(v['direct']+v['regular_accompaniment']) for v in keyed.values()),
             synthetic_evidence_conditions=tests,sha256={f:digest(dest/f) for f in ('native-clock-check.tsv','four-hit-evidence.tsv')})
    (dest/'evidence.json').write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps(out,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('private',type=Path)
    audit(parser.parse_args().private.resolve())
