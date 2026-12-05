# EASY/HARD 정밀 후검증과 원곡 분할 교정

o8(2)에서 중단된 BI050의 **32·64 경로 정밀 후검증을 모두 완료했다.** 같은 입력과 학습 손실을 유지하고, 원곡 분할 문제를 교정한 뒤 기존에 정한 채택 기준을 그대로 적용했다. 두 정밀도 모두 HARD 꼬리 오차 기준에서 탈락했다. **게임의 EASY/HARD 계산은 S를 유지하며 새 게이지 계수는 설치하지 않는다.**

## 입력 복원

기존 측정 ZIP 12개, 공개 Walkure JSON 2개, BEST 관측 ZIP 1개를 고정 SHA-256으로 확인했다. 원래 6,238행 `universe.tsv`와 실제 시각이 있는 2,835차분의 clocks를 복원했다. 네 원자료, 준비 단계 여섯 파일과 분할·보조 입력 여덟 파일의 SHA-256이 이전 완료점과 모두 같다. 고정 S 계산기의 EASY/HARD 표시값 5,670개도 기존 배포표와 전부 일치한다. [복원 기록](restoration.json)

첫 단계에서 기존 분할의 S/R을 다시 적합해 이전 EASY/HARD/격차 오차를 정확히 재현했다. 이 40회는 기준 모델의 재현이며 새 후보 학습으로 세지 않는다. 기존 결과는 `results/`에 보존한다.

## 원곡 경계 문제를 실제 원본으로 확인

이전 작업일지에 미완으로 남은 family 병합 차이를 구체화했다. 공개 표 메타데이터로 7개 연결성분, 14개 옛 원곡군, 27차분을 후보로 찾은 뒤, 27개 원본을 모두 MD5·SHA-256으로 확인했다. 같은 제목만으로 병합하지 않았다. 작곡가와 원본 제목이 맞고, 가능한 경우 충분히 많은 키음 파일의 전체 목록 지문도 같은지 검사했다.

총 17쌍을 확인했다. 16쌍은 키음 목록·작곡가·제목이 모두 일치했고, 한 쌍은 원본 제목·작곡가로 확인했다. 6개 원곡 성분을 병합했으며, 다른 작곡가와 다른 키음 목록을 가진 메타데이터 병합 후보는 기각했다. 이 조사는 메타데이터가 지목한 후보만 대상으로 한 제한된 원본 감사다. [메타데이터 감사](family-metadata-audit.json) · [원본 확인](family-confirmation.json)

그 결과 기존 개발·평가 경계를 가로지르던 한 원곡의 개발 4차분을 적합에서 제외했다. 개발 폴드가 갈렸던 같은 원곡도 하나의 family로 묶었다. 교정된 개발 집합은 **2,023차분·1,394원곡군**이며, 공개 EASY 987개·HARD 977개가 있다. 제외한 4개를 외부 평가의 분모에 더하지 않는다. 기존 외부 808개 정답은 후보 선발에 사용하지 않는다. 원본 및 차분별 교차표는 Git 밖에 둔다. [교정 입력](corrected-inputs.json)

기존의 보수적인 과대 병합은 이 작업에서 분리하지 않았다. 이번에 병합한 원곡만으로 데이터 전체의 원곡 독립성을 완전히 입증했다고 주장하지 않는다. 과거 808개는 이전에도 여러 번 평가된 역사적 비교군이며, 경계를 교정했다고 새 미사용 시험이 되지는 않는다.

## 같은 조건에서 다시 비교

교정된 family에서 두 가지 해시 분할을 만들고, 각 분할의 다섯 폴드마다 플레이어 보조 정답을 다시 추정했다. 보류 family와 기존 공개 정답이 있는 행에는 보조 정답이 들어가지 않음을 검사했다. S/R과 BI050 모두 같은 교정 분할에서 다시 적합한다. [보조 정답 경계 검사](corrected-auxiliary.json)

32·64 경로, 능력 격자 비율 1.025, 독립 판정 특징 4열과 강도 0.50을 사전에 고정했다. 64를 최종 정밀도로 쓰며, 두 정밀도 모두 같은 채택 기준을 통과해야 한다. 좋은 결과가 나오는 정밀도만 고르지 않는다. [고정 규약](corrected-protocol.json)

S 대비 두 분할 평균의 EASY·HARD·격차 MAE가 각각 낮아야 한다. 엄격 적중 합계는 줄면 안 되며, 각 분할에서 EASY 또는 HARD의 90백분위 오차가 0.02를 넘게 커지면 안 된다. 이 조건과 모델 손실·하이퍼파라미터·TOTAL/POOR 비용은 변경하지 않았다.

### 32·64 경로 최종 결과

| 교정 개발 집합, 두 분할 평균 | S | BI050 32 경로 | BI050 64 경로 |
| --- | ---: | ---: | ---: |
| EASY MAE | 0.934807 | 0.930071 | 0.929848 |
| HARD MAE | 0.805727 | 0.799898 | 0.797820 |
| HARD−EASY 격차 MAE | 0.773634 | 0.772477 | 0.771786 |
| 엄격 적중 합계 | 1,052 | 1,046 | 1,054 |
| T1 HARD 오차 90백분위 | 1.744 | 1.794 | 1.800 |

32 경로는 평균오차가 조금 줄었지만 엄격 적중이 6개 감소했고 T1 HARD의 90백분위 오차가 0.050 증가했다. 64 경로는 엄격 적중이 2개 늘었지만 같은 꼬리 오차가 0.056 증가했다. 두 후보 모두 허용한 증가폭 0.02를 넘었다. 평균의 작은 개선을 근거로 이 실패를 무시하거나 정밀도를 사후 선택하지 않았다. [최종 비교와 신뢰구간](precision-comparison.json) · [구간별 집계](precision-comparison.bands.tsv) · [32 경로 중간 완료점](precision32-comparison.json)

저장된 S·32·64 경로의 60개 lamp 모델에서 평균·표준화·커널 중심을 원래 훈련 행으로 다시 구성해 완전히 일치함을 확인했다. 이 검사는 모델을 다시 학습하지 않는다. [S 검산](corrected-S-centres.json) · [32 경로 검산](corrected-P32-centres.json) · [64 경로 검산](corrected-P64-centres.json)

2,835차분·7,479,431타를 대상으로 한 물리 특징 추출은 32 경로 약 413초, 64 경로 약 851초였다. 여섯 배치와 두 장비는 같은 채보의 반복 조건이며 독립 플레이어 수로 세지 않는다. 수치 정밀도 간 특징 변화도 정답을 읽지 않고 별도로 기록했다. [32 경로 추출](precision32-extraction.json) · [64 경로 추출](precision64-extraction.json) · [정밀도 민감도](precision-convergence.json)

이번 실제 적합은 총 **120 lamp회**다. 옛 분할 S/R 재현 40회, 교정 분할 S/R 재현 40회, 두 정밀도 후보 40회를 구분한다. 모형의 내부 반복, 다중 출력, bootstrap 재표집은 학습 횟수에 더하지 않았다. 개발 게이트에서 탈락했으므로 새 후보의 외부 808개 정확도 평가와 BEST 정확도 평가는 각각 0회다. BEST 원본은 개발 폴드의 보조 정답을 다시 만드는 데만 사용했다. Windows 빌드·ZIP·새 게이지의 제품 설치도 이 작업에서는 0회다.

## 재현

`PRIVATE`는 저장소 밖의 사용자 전용 경로다. `SOURCE`는 변경하지 않은 복원 S 소스다. 원본 BMS, BEST 관측, 차분별 정답·예측, 원곡 교차표와 모델 체크포인트는 공개 저장소에 넣지 않는다.

```bash
python -B v53/workspace/verify_inputs.py "$PRIVATE/inputs" --assemble
python -B v53/gaugefit/data/prepare.py "$PRIVATE/inputs" "$SOURCE" "$PRIVATE/prepared"
python -B v54/gauge/prepare_resume.py package "$PRIVATE/prepared" "$SOURCE" "$PRIVATE/dataset"
python -B v54/gauge/prepare_resume.py auxiliary "$PRIVATE/prepared" "$PRIVATE/dataset"
```

`prepare_resume.py`는 이전 입력 생성기의 공개 보고서 출력 위치만 비공개 폴더로 돌린다. 이전 v53 결과는 덮어쓰지 않는다. 메타데이터 후보와 원본 확인은 `family_audit.py`, `confirm_families.py`로 재현한다. Google에서 제공하는 두 전문표의 내용이 이전 해시와 달라 이번 감사에서는 별도 현재 파일과 해시를 사용했다. 나머지 네 표는 이전 해시와 같다. 원본 family 감사 자체를 이전 실행과 바이트 단위로 재현했다고 표현하지 않는다.

교정한 원곡 교차표를 만든 뒤 아래 순서로 진행한다.

```bash
python -B v54/gauge/corrected_inputs.py "$PRIVATE/dataset" "$PRIVATE/prepared" \
  "$PRIVATE/family-audit/confirmed-families.json" "$PRIVATE/dataset-corrected" \
  "$PRIVATE/prepared-corrected" --public v54/gauge/corrected-inputs.json
# corrected prepared 폴더에서 기존 players_fit.main()을 실행해 s_aux_0..4를 다시 만든다.
python -B v54/gauge/prepare_resume.py auxiliary "$PRIVATE/prepared-corrected" "$PRIVATE/dataset-corrected"
python -B v54/gauge/export_corrected_auxiliary.py "$PRIVATE/prepared-corrected" "$PRIVATE/dataset-corrected"
python -B v53/gaugefit/history/prepare_absorbing.py "$PRIVATE/prepared" "$SOURCE" \
  "$PRIVATE/precision32" --paths 32 --ratio 1.025 --mode-mask 1 --workers 4
# 같은 명령을 --paths 64와 별도 precision64 폴더로 실행한다.
# 생성된 run의 independent-stable.npz는 stable_absorbing.py로 만든다.
python -B v54/gauge/train_corrected.py "$PRIVATE/dataset-corrected" "$PRIVATE/fits-corrected" \
  --name S --split 0 --output v54/gauge/corrected-results
# split 1도 실행한 뒤 BI050P32/BI050P64에 같은 두 분할과 strength 0.50을 사용한다.
```

`train_corrected.py`는 개발 집합 크기 검사와 소스 지문을 교정된 명세에 연결한다. 기존 적합·예측 함수와 수치 게이트는 그대로 호출한다. `analyze_corrected.py`가 같은 게이트를 적용하고, `execution.py`가 완료된 실제 lamp 적합 이벤트만 센다. [실행 대장](fit-ledger.tsv) · [실행 수 집계](execution.json)
