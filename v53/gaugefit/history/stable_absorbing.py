"""Select numerically steadier mean/fourth coordinates before accuracy evaluation."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
KEEP=[0,1,4,5]
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('run',type=Path);p.add_argument('--public',type=Path)
    a=p.parse_args()
    a.run=a.run.resolve()
    if a.run.is_relative_to(HERE.parents[2]):raise ValueError('Individual features must stay outside the repository')
    source_report=json.loads((a.run/'report.json').read_text())
    computed=source_report.get('computed_modes',['cluster','independent'])
    if not computed or not set(computed)<=set(['cluster','independent']):raise ValueError('computed modes')
    report={'schema':'gaugefit-absorbing-stable-design-1','kept_coordinates':KEEP,
        'columns_per_lamp':4,'original_columns_per_lamp':8,
        'meaning':['keyboard_mean','keyboard_fourth','controller_mean','controller_fourth'],
        'reason':'16-to-64 quadrature sensitivity in within-path SD and layout-mean SD; decided before v2 accuracy evaluation',
        'excluded_coordinate_error_basis':'numerical feature convergence only, no reference labels',
        'original_features_preserved':True,'actual_fits':0,
        'selection_script_sha256':sha(__file__),'source_run_fingerprint':source_report['run_fingerprint'],
        'computed_modes':computed,
        'outputs':{}}
    for name in ['cluster','independent']:
        src=a.run/(name+'.npz');dst=a.run/(name+'-stable.npz')
        if name not in computed:
            if src.exists() or dst.exists():raise ValueError('Uncomputed mode must not have a feature file')
            continue
        with np.load(src,allow_pickle=False) as d:
            md=d['md'];easy=d['easy'];hard=d['hard']
        assert easy.shape==hard.shape==(len(md),8)
        assert np.isfinite(easy).all() and np.isfinite(hard).all()
        np.savez(dst,md=md,easy=easy[:,KEEP],hard=hard[:,KEEP])
        with np.load(dst,allow_pickle=False) as check:
            assert np.array_equal(check['md'],md)
            assert np.array_equal(check['easy'],easy[:,KEEP]) and np.array_equal(check['hard'],hard[:,KEEP])
        report['outputs'][name]={'charts':len(md),'source_sha256':sha(src),'stable_sha256':sha(dst)}
    (a.run/'stable-selection.json').write_text(json.dumps(report,indent=2)+'\n')
    if a.public:a.public.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report),flush=True)
if __name__=='__main__':main()
