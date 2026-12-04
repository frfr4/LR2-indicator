"""공개 집계의 수치 일관성을 확인한다."""
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
def read(name):
    return json.loads((HERE/'results'/(name+'.json')).read_text())


def main():
    identity=read('identity')
    summary=read('result')
    bands=read('contrasts')
    stamp=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    assert stamp==summary['signature']
    for src in (HERE/'study.py',HERE/'protocol.md',HERE.parent/'fingering/players_fit.py',HERE.parent/'learningcurve/run.py'):
        assert hashlib.sha256(src.read_bytes()).hexdigest()==identity['code'][src.name]
    report=summary['report']
    assert set(report)==set(bands)=={'easy-0','easy-1','hard-0','hard-1'}
    gate=True
    for name,row in report.items():
        a,b,c=[row['models'][k] for k in ('scalar','profiles','shuffled')]
        assert 0<row['star_charts']<=row['charts'] and row['observations']>row['charts']
        for other in (a,c):
            gate=gate and all(b[k]<other[k] for k in ('brier','mae'))
        groups=bands[name]['bands']
        assert sum(groups[k]['n'] for k in ('under25','25to28','above28'))==row['star_charts']
        assert abs(bands[name]['brier']['delta']-(b['brier']-a['brier']))<1e-12
        for k in ('scalar','profiles','shuffled'):
            assert groups['all']['strict'][k]==row['models'][k]['strict']
            assert abs(groups['all']['mae'][k]-row['models'][k]['mae'])<1e-10
        print(name, row['star_charts'],f"BEST Brier {a['brier']:.5f}→{b['brier']:.5f}, 가림 별값 MAE {a['mae']:.5f}→{b['mae']:.5f}")
    assert gate==summary['auxiliary_gate']


if __name__=='__main__':
    main()
