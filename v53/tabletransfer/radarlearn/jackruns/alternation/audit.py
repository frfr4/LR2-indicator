"""연구 가격 C++ 검산. 실제 7,188개는 동결 예측과 원본 네이티브 측정을 대조한다."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from measure import sha,table

HERE=Path(__file__).resolve().parent
AXES=('NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOF-LAN')


def audit(private):
    out=private/'jackruns-20261204/alternation'
    chosen=json.loads((out/'frozen.json').read_text())['selected']
    costs=chosen['features'][1:]
    feats={r['md5']:r for r in table(out/'features.tsv')}
    report={}
    with TemporaryDirectory() as work:
        exe=Path(work)/'price'
        subprocess.run(['c++','-std=c++17','-O2',str(HERE/'price.cpp'),'-o',str(exe)],check=True)
        for phase,source,scores in [('catalog',private/'tabletransfer/native.tsv',out/'predictions.tsv'),
              ('external',private/'radarlearn-20261204/data/external/native.tsv',out/'external-predictions.tsv')]:
            native=table(source);py={r['md5']:r for r in table(scores)}
            payload=''.join(' '.join([r['md5'],r['axis_tech'],*[feats[r['md5']][c] for c in costs]])+'\n' for r in native)
            lines=subprocess.check_output([exe,*map(str,chosen['coefficients'])],input=payload,text=True).splitlines()
            cpp={md:float(v) for md,v in csv.reader(lines,delimiter='\t')}
            assert set(cpp)==set(py)=={r['md5'] for r in native}
            err=max(abs(v-float(py[md]['TECH'])) for md,v in cpp.items())
            fixed=sum(float(r['axis_'+a.lower().replace('-','')])==float(py[r['md5']][a]) for r in native for a in AXES if a!='TECH')
            assert err<1.e-8 and fixed==7*len(native)
            report[phase]=dict(rows=len(native),unchanged=fixed,max_difference=err,predictions_sha256=sha(scores))
    train_ids={r['md5'] for r in table(private/'radarlearn-20261204/data/train/charts.tsv')}
    counts={}
    for name,rows in [('training_original', [r for k,r in feats.items() if k in train_ids]),('all',list(feats.values()))]:
        counts[name]=dict(rows=len(rows),at_least_one=sum(float(r['switches'])>0 for r in rows),
                          full_grip=sum(float(r['full_grip'])>0 for r in rows),
                          repeated=sum(float(r['continued'])>0 for r in rows),
                          with_parallel_anchor=sum(float(r['parallel_anchor'])>0 for r in rows))
    return dict(cpp=report,occurrence=counts)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path)
    print(json.dumps(audit(p.parse_args().private),indent=2))
