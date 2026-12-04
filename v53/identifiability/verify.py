"""공개 집계에서 원본 복구 수, 분할별 근거와 최종 판정을 대조한다."""
import json
from pathlib import Path
from subprocess import run
import sys

HERE=Path(__file__).resolve().parent


def read(name):
    return json.loads((HERE/name).read_text())


def main():
    inputs=read('sources/results/inventory.json')
    raw=read('events/results.json')['development']
    external=read('sources/results/external-clocks.json')
    if (raw['archive_matches'],external['exact_key_clock'],external['exact_full_clock'])!=(2027,808,808):
        raise ValueError('원본과 기존 시계 검산 수 불일치')
    if any(row['requested']!=row['md5_verified'] or row['missing'] for row in inputs.values()):
        raise ValueError('원본 바이트 미확인')
    if sum(row['md5_verified'] for row in inputs.values())!=2835:
        raise ValueError('타건 시각이 있는 차분 수 불일치')
    hold=read('holdstudy/result.json')
    if (hold['scope']['hold_active'],hold['scope']['no_hold'],hold['actual_fits']) != (386,1254,32):
        raise ValueError('원곡군 분리 후 LN 점유 표본 또는 적합 횟수 불일치')
    if (hold['eligible_for_external'] or read('flex/results/decision.json')['eligible']
        or read('objective/results/decision.json')['selected'] is not None):
        raise ValueError('개발 판정 불일치')
    transfer=read('../psychometrics/results/transfer/decision.json')
    if transfer['eligible'] or transfer['external_808_used'] or not transfer['tests']['hard_identical']:
        raise ValueError('게임 보조 목표 판정 불일치')
    cold=read('../psychometrics/cold/results.json')
    if cold['transfer_gate'] or cold['differing_game_star_predictions']!=0:
        raise ValueError('차분 BEST 비사용 실험의 공개 판정 불일치')
    run([sys.executable,'-B','-S',str(HERE.parent/'psychometrics/verify.py')],check=True)
    print('개발 2,027·적합 제외 808개 원본 검산, 손 점유·운지·목표·선수 반응 대조 일치. 기준 S.')


if __name__=='__main__':
    main()
