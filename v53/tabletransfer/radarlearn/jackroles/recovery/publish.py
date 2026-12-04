"""회복 모형의 동결 지문·원곡군별 집계·설정표를 공개 파일로 옮긴다."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent


def read(p):return json.loads(p.read_bytes())


def publish(private,output):
    p=private/'jackroles-recovery-20261204'
    r=read(p/'frozen.json');v=read(p/'validation.json');f=read(p/'features.json')
    from_hash=hashlib.sha256((p/'frozen.json').read_bytes()).hexdigest()
    assert v['marker']['frozen_sha256']==from_hash and f['sha256']==r['feature_sha256']
    cp=p/'checkpoints'/r['input_sha256']
    trials=[read(t) for t in sorted(cp.glob('*.json'))]
    assert len(trials)==r['settings']
    fields=['mode','ridge','axis_optimizations','oof_macro','select_macro','nonzero_full_parameters']
    output.mkdir(parents=True,exist_ok=True)
    with (output/'settings.tsv').open('w') as stream:
        w=csv.DictWriter(stream,fieldnames=fields,delimiter='\t',lineterminator='\n');w.writeheader()
        for a in trials:
            w.writerow(dict(mode=a['mode'],ridge=a['ridge'],axis_optimizations=a['axis_optimizations'],
                            oof_macro=a['oof']['macro'],select_macro=a['select']['macro'],
                            nonzero_full_parameters=sum(x>0 for row in a['full'] for x in row)))
    keep=('spec_sha256','input_sha256','feature_sha256','predictions','training_charts','training_families','select_charts','select_families',
          'settings','axis_fits','diagnostic_axis_fits','distinct_full_vectors','features','tau_ms','gates','development_pass',
          'changed_cells_by_role','maximum_change_by_role')
    public={k:r[k] for k in keep}
    public['nonlinear_selections']={n:{k:z[k] for k in ('ridge','full','gradient_zero','oof','select')} for n,z in r['selected'].items()}
    public.update(baseline=r['baseline'],motion_only=r['no_S_diagnostic'],physical={k:f[k] for k in ('charts','fields','synthetic_comparisons','speed_comparisons','min_gain')},
                  held=v,fit_source_sha256=hashlib.sha256((ROOT/'train.py').read_bytes()).hexdigest())
    (output/'results.json').write_text(json.dumps(public,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('private',type=Path);ap.add_argument('output',type=Path)
    a=ap.parse_args();publish(a.private,a.output)
