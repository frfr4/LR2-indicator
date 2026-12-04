"""공개 설정 수와 동결 후보의 공통 판정을 원자료 없이 대조한다."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT/name).read_bytes())


def main():
    first = read("pairloss/results/first.json")
    second = read("pairloss/results/second.json")
    joint = read("pairloss/results/joint.json")
    easy = read("deeprecovery/results/frozen.json")
    exact = read("deeprecovery/results/exact_model.json")
    hard = read("survivalstudy/results/decision.json")
    neutral = read("survivalstudy/neutral/results/decision.json")
    radar = read("axisroles/result.json")
    tracks = {
        "공통 플레이어 1차": 2 * first["frozen"]["settings_per_gauge"],
        "중첩 S 잔차": 2 * second["settings_per_gauge"],
        "공통·격차 공동 모델": joint["settings"],
        "EASY 종반": easy["settings"],
        "EASY 정밀": exact["settings"],
        "HARD 생존": hard["search_candidates"],
        "HARD 중립 피해": neutral["search_candidates"],
        "레이더": radar["frozen"]["configurations"],
    }
    if list(tracks.values()) != [18432, 3456, 180, 4096, 95, 1280, 1536, 6000]:
        raise ValueError("계열별 완료 설정 수 불일치")
    if not (sum(tracks.values()) == 35075 and second["control_settings_per_gauge"] * 2 == 96):
        raise ValueError("신규 후보 및 별도 대조 수 불일치")
    if any((first["gate"],second["gate"],joint["passed"],easy["dev_pass"],exact["dev_pass"],
            neutral["eligible_for_heldout"])) or not hard["eligible_for_heldout"]:
        raise ValueError("개발 단계 판정 불일치")
    if radar["model"] != "S":
        raise ValueError("레이더 판정 불일치")
    decisions = []
    for stage in ("first","followup"):
        decisions.extend(read(f"campaign_eval/results/{stage}/decisions.json"))
    if {r["candidate"] for r in decisions} != {"easy","hard","easy_cost"}:
        raise ValueError("실제 평가된 후보 명단 불일치")
    for row in decisions:
        comparisons = row["comparison"]
        worsened = sorted(metric for metric,(s,candidate) in comparisons.items() if candidate > s)
        if len(comparisons)!=7 or not worsened or worsened!=sorted(row["larger_errors"]) or row["seven_measure_keep"]!="S":
            raise ValueError(f"7개 측정값과 채택 판정 불일치 {row['candidate']}")
    print(f"신규 후보 {sum(tracks.values()):,}개, 앵커 대조 96개, 808개에서 평가한 동결 후보 3개, S 유지")


if __name__ == "__main__":
    main()
