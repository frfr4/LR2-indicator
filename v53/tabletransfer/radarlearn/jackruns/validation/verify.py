"""공개 집계의 분모, 반올림 전 회귀와 동결 지문을 표준 라이브러리로 검산한다."""
import csv
import json
from pathlib import Path


def verify(here):
    data=json.loads((here/'results.json').read_bytes())
    model=data['models']
    assert set(model)=={'JACK','TECH'}
    originals={'JACK':'f7c688d268dc1cbdf00d111b01cd5459c192d03836aaa45c8fa803a4d244f67c',
               'TECH':'4a4e9c7817a02dc3db1165d3261e7b568317c931f19e9a5210d85562fd86d4ae'}
    for axis,source in originals.items():
        x=model[axis]
        assert x['receipt']['predictions_sha256']==source
        assert x['changes']['fixed_other_axis_cells']==(6420+768)*7
        for phase,count in [('confirm',545),('confirm_expanded',537),('confirm_isolated',450),('external_confirm',301)]:
            assert x[phase]['charts']==count
        assert x['external_confirm']['families']==300 and x['external_confirm']['reference_peak']['S']['charts']==0
        assert x['historical']['all']['S']['user_top1']==[96,97]
        assert x['historical']['all']['peak']['S']['charts']==428
        assert x['blind30']['S']['initial']['hits_and_denominators']['주축_또는_결합']==[20,27]
        assert x['blind30']['S']['revised_explicit']['hits_and_denominators']['주축_또는_결합']==[21,27]
    with (here/'controls.tsv').open() as f:
        controls=list(csv.DictReader(f,delimiter='\t'))
    assert len(controls)==data['synthetic']['named_cases']==161 and data['synthetic']['unique_bms']==141
    assert len({r['case'] for r in controls})==len(controls)
    for r in controls:
        assert float(r['candidate_98'])<=float(r['candidate'])<=float(r['candidate_102'])
        if r['kind']=='altbursts':
            assert int(r['run2'])+int(r['run3'])==10 and int(r['run4'])+int(r['run5p'])==0
    for phase,n in [('native',6420),('external',768),('synthetic',141)]:
        speed=data['speed']['results'][phase]
        assert speed['charts']==n and speed['pairs']==n*12 and speed['decreases']==0
        assert speed['changed_classifications']==0 and speed['max_price_error_against_scaling']<1e-6
        if phase!='synthetic':
            assert speed['max_native_cpp_frozen_difference']<1e-8
    legacy=data['speed']['results']['legacy']
    assert legacy['pairs']==468 and legacy['decreases']==0
    novel=data['novel']
    assert novel['charts']==novel['families']==13 and novel['axis_targets']==0 and novel['jack_cpp_python_max']<1e-8
    print('동결 2계열, 6,420+768 원본 및 신규 13원곡, 161 합성 조건과 468개 기존 속도쌍 집계 검산 완료')


if __name__=='__main__':
    verify(Path(__file__).resolve().parent)
