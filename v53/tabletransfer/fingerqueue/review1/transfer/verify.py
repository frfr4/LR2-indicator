"""훈련·내부·외부 원곡 방화벽과 C++의 게이지별 OOF 가격을 다시 검사한다."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from baseline import components, nested_s, tab, HERE
from controls import run as controls


def run(p):
    work=p/'review1-transfer-20261204';nest=work/'nested-s'
    groups={r['md5']:r for r in tab(p/'tabletransfer/splits.tsv')}
    mapping,blocked,six=components(p)
    with np.load(p/'repro/run/s_inputs.npz') as z:
        original=z['md'].tolist()
        expected=[k for k in original if groups[k]['role']=='historical_train' and mapping[k] not in blocked|six]
    full=np.load(nest/'final.npz')
    assert full['md5'].tolist()==expected and full['family'].tolist()==[mapping[k] for k in expected]
    assert not ({mapping[k] for k in expected}&(blocked|six))
    predicted_folds=[]
    features=tab(work/'features.tsv')
    assert [r['md5'] for r in features]==expected
    req=json.loads((work/'decision.json').read_bytes())
    sig=hashlib.sha256(json.dumps(req['signatures'],sort_keys=True).encode()).hexdigest()
    ckpt=work/'fits'/sig
    max_error=0.;cells=0;fixed=0
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/'price'
        subprocess.run(['c++','-std=c++17','-ffp-contract=off','-O2',str(HERE.parents[1]/'infer.cpp'),'-o',exe],check=True)
        for rep in ('select','confirm'):
            oof=np.load(work/(rep+'-oof.npz'))
            assert np.array_equal(oof['md5'],full['md5'])
            folds=nested_s.table.split_fold(full['family'],rep)
            for i in range(4):
                name=rep+str(i);f=np.load(nest/(name+'.npz'))
                train=f['train'];val=f['val'];inner=f['inner'];family=f['family']
                if not np.array_equal(folds==i,val) or not np.array_equal(train,~val):raise ValueError('외부 분할 불일치')
                for j in (0,1):
                    if set(family[train&(inner!=j)])&set(family[(train&(inner==j))|val]):raise ValueError('중첩 누출')
                predicted_folds.append(name)
                for arm in ('aligned','mean'):
                    coef=json.loads((ckpt/(arm+'-'+name+'.json')).read_bytes())['physical_coefficients']
                    buf=io.StringIO();print(2,file=buf)
                    for g in (0,1):
                        print(0,file=buf)
                        for k in (0,1):print(0,1,format(coef[g] if k==g else 0.,'.17g'),file=buf)
                    x=np.array([[float(r[arm+'_'+g]) for g in ('easy','hard')]for r in features])
                    np.savetxt(buf,np.column_stack((f['base'][val],x[val])),fmt='%.17g')
                    result=np.loadtxt(io.StringIO(subprocess.check_output([exe],input=buf.getvalue(),text=True)))
                    v=oof[arm][val]
                    max_error=max(max_error,float(abs(v-result).max()));cells+=v.size
                    fixed+=int(np.sum((result==f['base'][val])&(x[val]==0)))
                    if not np.array_equal(np.floor(v*100+.5),np.floor(result*100+.5)) or max_error>1e-10:
                        raise ValueError('C++ 계산 불일치')
    if controls((work/'measure').resolve())!=json.loads((work/'controls.json').read_bytes()):
        raise ValueError('합성 실물 입력 불일치')
    report=dict(out_of_fold_cells=cells,cpp_max_raw_abs=max_error,cpp_display_mismatches=0,
                zero_exposure_unchanged_cells=fixed,outer_folds_verified=len(predicted_folds),
                presented_family_overlap=0,reserved_family_overlap=0,synthetic_chart_controls=7,
                source_sha256={str(s.relative_to(p)):hashlib.sha256(s.read_bytes()).hexdigest() for s in
                (p/'gauge-blind-pairs-20261204/presented.json',p/'tabletransfer/splits.tsv',
                 p/'radarlearn-20261204/data/external/old-crosswalk.tsv',p/'radarlearn-20261204/data/external/charts.tsv')})
    (work/'verify.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('private',type=Path)
    run(ap.parse_args().private.resolve())
