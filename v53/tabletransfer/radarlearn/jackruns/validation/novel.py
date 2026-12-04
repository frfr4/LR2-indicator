"""동결 후 가족이 분리된 신규 13원본을 다시 열어 JACK과 TECH 단독 후보를 검사한다."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess

import numpy as np

from synthetic import chart_rows,parse
from raw_cache import rows

AXES=('NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOF-LAN')


def run(p):
    w=p/'jackruns-20261204'
    d=p/'radarlearn-20261204/jackruns/sources/additional'
    phy=rows(d/'physical-relative.tsv')
    assert len(phy)==13 and len({r['family'] for r in rows(d/'pairs.tsv')})==13
    paths=[d/r['bms'] for r in phy]
    for r,path in zip(phy,paths,strict=True):
        assert hashlib.md5(path.read_bytes()).hexdigest()==r['md5']==path.stem
    ids=[q.stem for q in paths]
    feat=chart_rows(w/'extract',paths,1)
    source=w/'alternation/additional'
    native={r['md5']:r for r in rows(source/'native.tsv')}
    techno={r['md5']:r for r in rows(source/'predictions.tsv')}
    assert set(native)==set(techno)==set(ids)
    raw=parse(subprocess.check_output([w/'validation/raw'],input=''.join(str(q)+'\n' for q in paths),text=True))
    raw_s={r['md5']:float(r['base']) for r in raw}
    assert all(f'{raw_s[k]:.2f}'==f'{float(native[k]["axis_jack"]):.2f}' for k in ids)
    stream=io.StringIO()
    writer=csv.DictWriter(stream,fieldnames=[*next(iter(feat.values())),'S_JACK_RAW'],delimiter='\t',lineterminator='\n')
    writer.writeheader()
    for key in ids:
        writer.writerow(dict(feat[key],S_JACK_RAW=raw_s[key]))
    priced=parse(subprocess.check_output([w/'model/price',w/'model/coefficients.tsv'],input=stream.getvalue(),text=True))
    charges={r['feature']:float(r['weight']) for r in rows(w/'model/coefficients.tsv')}
    jack={r['md5']:float(r['JACK_raw']) for r in priced}
    raw_values={k:dict(feat[k],S_JACK_RAW=raw_s[k]) for k in ids}
    diff=max(abs(jack[k]-sum(float(raw_values[k][z])*s for z,s in charges.items())) for k in ids)
    assert diff<1e-8
    base=np.array([[float(native[k]['axis_'+a.lower().replace('-','')]) for a in AXES] for k in ids])
    raw_before=np.array([raw_s[k] for k in ids])
    candidate={'TECH':np.array([[float(techno[k][a]) for a in AXES] for k in ids]),'JACK':base.copy()}
    candidate['JACK'][:,3]=[jack[k] for k in ids]
    report={'charts':len(ids),'families':13,'jack_cpp_python_max':diff,'axis_targets':0,
            'sources':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in (source/'native.tsv',source/'predictions.tsv',d/'physical.tsv')},
            'reproduction':json.loads((d/'summary.json').read_bytes())['charts_by_hits_and_reproduction']}
    for a,b in candidate.items():
        i=AXES.index(a)
        assert np.array_equal(np.delete(b,i,axis=1),np.delete(base,i,axis=1))
        delta=b[:,i]-(raw_before if a=='JACK' else base[:,i])
        report[a]={'increases':int((delta>0).sum()),'decreases':int((delta<0).sum()),'unchanged':int((delta==0).sum()),
                   'mean':float(delta.mean()),'median':float(np.median(delta)),'min':float(delta.min()),'max':float(delta.max()),
                   'base_axis_leaders':int((base[:,i]>=base.max(1)).sum()),'axis_leaders':int((b[:,i]>=b.max(1)).sum()),
                   'changed_leaders':int(np.any((base==base.max(1,keepdims=True))!=(b==b.max(1,keepdims=True)),axis=1).sum())}
    (w/'validation/novel.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report)


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('private',type=Path)
    run(a.parse_args().private.resolve())
