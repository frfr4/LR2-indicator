"""선발된 같은 24개 대조 원곡과 두 대상에 기존 등간격 3블록 판독을 별도 적용한다."""
import argparse
import importlib.util
import json
from pathlib import Path
from statistics import median
from audit import HERE, RL, TARGETS

spec=importlib.util.spec_from_file_location('previous_clock_examples',RL/'jackruns/cases.py')
prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)


def trace(private,out):
    result=json.loads((out/'summary.json').read_text())
    inputs=set(TARGETS)
    for x in result['targets'].values():inputs.update(x['matched_ids'])
    values={}
    for k in sorted(inputs):
        chart=prior.chart_path(private,k)
        t,m,_=prior.frames(private/'identifiability-events/extract',chart)
        chains,_,_=prior.chains(private/'jackruns-20261204/extract',chart,t,m)
        count,all_found=prior.projected_short(chains,t,m)
        found=sorted([(t[b[0][1][0]],t[b[-1][1][-1]],s) for b,s,_ in all_found])
        values[k]=dict(nonoverlap=count,all=len(found),with_interposed=sum(s>0 for a,b,s in found),
                       first_span=list(found[0]) if found else [],per_second=count/(t[-1]-t[0]))
    for k,r in result['targets'].items():
        md=r['md5'];matches=r['matched_ids']
        r['regular_three_block']=values[md]
        r['regular_three_peer_median_s']=median(values[v]['per_second'] for v in matches)
    (out/'detailed.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    public={k:v for k,v in result.items() if k!='targets'}
    public['classes']={c:{k:v for k,v in r.items() if k!='matched_ids'} for c,r in result['targets'].items()}
    # Private raw charts, per-player events and lamp values are never read by these diagnostics.
    (out/'results.json').write_text(json.dumps(public,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args();trace(a.private.resolve(),a.out.resolve())
