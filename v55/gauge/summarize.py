"""Assemble completed development outcomes and representative aggregate changes."""
from __future__ import annotations
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
NAMES=('MARGIN','MOTION_COST','RECOVERY_LINK','MARGIN_LINK','MOTION_SUPPORTED')
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main(args):
    d=np.load(args.previous/'dataset-corrected/development.npz',allow_pickle=False)
    chosen=json.loads((args.private/'representatives/selection.json').read_text())['selected']
    baseline=json.loads((HERE/'baseline-metrics.json').read_text())['metrics']
    results={};bands=[];private_representatives=[]
    for name in ('S',*NAMES):
        if name=='S':
            metrics=[baseline[str(split)] for split in (0,1)];passed=None;failures=None
        else:
            report_path=HERE/'results'/f'{name}_comparison.json';report=json.loads(report_path.read_text())
            metrics=[report['splits'][str(split)]['candidate'] for split in (0,1)]
            passed=report['development_gate_passed'];failures={key:row['gate']['failures'] for key,row in report['splits'].items()}
        result=dict(mean_mae={g:float(np.mean([m[g]['all']['mae'] for m in metrics])) for g in ('easy','hard','gap')},
            strict_hits_across_repeated_splits=sum(m[g]['all']['strict_hits'] for m in metrics for g in ('easy','hard')),
            gate_passed=passed,failed_checks=failures)
        results[name]=result
        for split,m in enumerate(metrics):
            for gauge in ('easy','hard','gap'):
                for group,row in m[gauge].items():
                    bands.append([name,split,gauge,group,row['n'],row['families'],row.get('mae','NA'),
                        row.get('p90','NA'),row.get('maximum','NA'),row.get('bias','NA'),
                        row.get('strict_hits','NA'),row.get('strict_eligible','NA')])
        values=[]
        for split in (0,1):
            r=json.loads((HERE/'results'/f'{name}_split{split}.json').read_text())
            z=np.load(args.private/'fits'/r['digest']/'oof.npz',allow_pickle=False)
            assert np.array_equal(z['md'],d['md']);values.append(z['pred'])
        cents=lambda x:np.copysign(np.floor(np.abs(x)*100+.5),x)
        rep=[]
        for c in chosen:
            i=c['index'];j=('easy','hard').index(c['gauge'])
            error=[float((cents(v[i,j])-cents(d['Y'][i,j]))/100) for v in values]
            base=[float((cents(v[j])-cents(d['Y'][i,j]))/100) for v in c['oof']]
            rep.append(dict(md5=c['md5'],gauge=c['gauge'],direction=c['direction'],error=error,
                            baseline_error=base,mean_absolute_change=float(np.mean(np.abs(error))-np.mean(np.abs(base)))))
        delta=np.array([row['mean_absolute_change'] for row in rep])
        result['representatives']=dict(charts=len(rep),improved=int((delta < -1e-9).sum()),
            worsened=int((delta > 1e-9).sum()),unchanged=int((np.abs(delta)<=1e-9).sum()),
            mean_absolute_error_change=float(delta.mean()),independent_validation=False)
        private_representatives.append(dict(model=name,rows=rep))
    out=io.StringIO();csv.writer(out,delimiter='\t',lineterminator='\n').writerows([
        ['model','split','gauge','group','charts','families','mae','p90','maximum','bias','strict_hits','strict_eligible'],*bands])
    (HERE/'comparison.bands.tsv').write_text(out.getvalue())
    private_path=args.private/'representatives/model-changes.json'
    private_path.write_text(json.dumps(private_representatives,ensure_ascii=False,indent=2)+'\n')
    report=dict(schema='v55-gauge-five-round-summary-1',models=results,
        decision='all_five_rejected_keep_deployed_v54_S_gauge',new_candidate_lamp_fits=100,
        protocol_sha256=sha(HERE/'protocol.json'),adaptive_protocol_sha256=sha(HERE/'adaptive-protocol.json'),
        private_representative_comparison_sha256=sha(private_path),
        outside808_opened=False,new_independent_human_accuracy_evaluation=False,
        note='Repeated split hits are not independent chart counts. Representative changes describe the selected development cases only. All fixed group metrics and every rejection remain in the detailed comparison files.',
        source_sha256=sha(Path(__file__)))
    assert all(not results[name]['gate_passed'] for name in NAMES)
    (HERE/'comparison.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(json.dumps({name:{key:value for key,value in result.items() if key!='failed_checks'} for name,result in results.items()}))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('previous',type=Path);p.add_argument('private',type=Path);main(p.parse_args())
