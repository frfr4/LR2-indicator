"""비공개 원본 없이 공개한 다축 학습 지문·가격 및 회귀 표의 무결성을 검사한다."""
import csv
import gzip
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def require(test,why):
    if not test:raise ValueError(why)


def verify():
    result=json.loads((HERE/'result.json').read_bytes())
    audit=json.loads((HERE/'audit.json').read_bytes())
    with gzip.open(HERE/'trials.tsv.gz','rt') as f:
        trials=list(csv.DictReader(f,delimiter='\t'))
    require([int(r['id']) for r in trials]==list(range(512)),'훈련 번호')
    require(len({r['train_oof_sha256'] for r in trials})==512,'중복 가림 예측')
    require(result['axis_fits']==[7680,60,5],'적합 집계')
    for name,expected in result['source_sha256'].items():
        if '/' not in name:
            require(hashlib.sha256((HERE/name).read_bytes()).hexdigest()==expected,name)
    require(audit['n']==6420 and audit['cpp_python_max_difference']<1e-9,'C++ 원속')
    require(audit['full_raw_bms']['raw_cells']==240 and audit['full_raw_bms']['max_difference']<1e-9,'실물 원속')
    require(audit['original_layout_speed_pairs']==12840 and audit['minimum']>=0,'실물 가속')
    require(audit['layout_6_pairs']==76200 and audit['layout_6_declines']==0,'여섯 배치 가속')
    syn=audit['synthetic']
    require((syn['original_pairs'],syn['extra_random_pairs'],syn['declines'])==(468,312,0),'합성 가속')
    print('512개 서로 다른 교차예측·7,745회 축별 적합·6,420개 C++ 대조·실제와 합성 가속 회귀 집계 일치')


if __name__=='__main__':verify()
