"""공개 결과만으로 적합 수와 대조별 분모·평가 구분을 확인한다."""
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def verify():
    j=json.loads((HERE/"result.json").read_text())
    a=json.loads((HERE/"audit.json").read_text())
    assert j["spec"]["protocol_sha256"]==hashlib.sha256((HERE/"protocol.md").read_bytes()).hexdigest()
    assert j["model_settings"]==1 and j["actual_fits"]==3==j["held_fits"]+j["all_data_fits"]
    assert j["pairs"]==j["families"]==2 and j["passages"]==4
    assert len(j["spec"]["feature_names"])==9 and j["candidate_selection_events"]==0
    for row in (j["held"],j["training"],*j["baselines"].values()):
        assert row["correct"]+row["opposite"]+row["tie"]==row["compared"]==2
    assert j["held"]["correct"]==0 and j["held"]["opposite"]==2
    assert j["training"]["correct"]==2 and j["all_swaps_antisymmetric"]
    assert a["checkpoints"]==3 and a["additional_fits"]==0 and a["gradient_linf_max"]<=1e-12
    assert sum(a["held_error_largest_opposing_feature"].values())==j["held"]["opposite"]
    print("원곡 보류 2회, 두 원곡 전체 1회, 무학습 대조 및 독립 계수 검산 완료")


if __name__=="__main__":
    verify()
