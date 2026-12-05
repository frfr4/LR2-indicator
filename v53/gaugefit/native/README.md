# 게이지 원본 입력과 실제 기록 검산

2026-12-05 KST. 현재 설치된 S+JACK 계산을 바꾸지 않고, 후속 게이지 후보에 필요한 입력과 게이지 비용을 분리해 고정한다. 입력 추출은 모델 적합 없이 수행했고, 아래 가산커널 검산에서만 기존 S 복원과 λ0 대조의 램프 적합 4개를 별도로 실행했다. Windows 빌드와 UI 변경은 없다. 원본 BMS, 식별자별 결과, 선수 기록과 지력은 비공개 작업 폴더에 둔다.

## 원본에서 같은 계산을 꺼내는 경로

[export.cpp](export.cpp)는 실제 `decodeChart → v44::measure → conversion::estimate → player_s::encode/evaluate`를 사용한다. [build.py](build.py)는 컴파일러가 보고한 실제 의존 파일 103개의 해시를 [build.json](build.json)에 기록했다. 데이터 출력을 위한 Linux 진단 실행 파일이며 게임 패키지를 만들지 않는다.

[collect.py](collect.py)는 원본 SHA와 바이너리 SHA가 일치할 때만 캐시를 재사용한다. 과거 동일 원본의 S+JACK 결과에 대해 레이더 8축, 표시 전 EASY/HARD, 표시 EASY/HARD를 완전 일치로 검사한다. 원본 시각을 속도 배율로 나누고 BPM에 같은 배율을 곱한다. 키 레인을 치환할 때 동시 입력의 정렬을 다시 하며 RANK, 원래 TOTAL, 스크래치 쪽은 유지한다.

| 확인 | 실제 범위 | 결과 |
|---|---:|---|
| 첫 직접 대조 | 원본 4개, 한 프로세스 | 이전 S+JACK 결과와 완전 일치 |
| 원본 전체 입력 추출 | 원본 1,007개 | 이전 레이더·게이지 결과와 완전 일치 |
| 6배치와 속도 | 원본 29개 × 6 × 3 = 522조건 | 이전 결과와 완전 일치 |
| 위 행의 정배치·원속도 | 29조건 | 163좌표·비용·손·순서를 포함한 전체 출력이 원본 행과 완전 일치 |
| 위 속도 행의 인접 대조 | 348쌍 | 반올림 전 JACK/CHORD/EASY/HARD 하락 0 |
| TOTAL 재측정 | 첫 4개 × 26 = 104조건 | 중립좌표 불변, 회복·POOR 방향 검사 통과 |

배치는 `1234567`, `7654321`, `1357246`, `6427531`, `1324657`, `7564231`; 속도는 98%, 100%, 102%다. 6배치는 한 채보의 반복 측정이며 독립 표본으로 세지 않는다. 전체 입력 추출은 **1,036프로세스, 1,529조건**, 첫 직접 대조와 TOTAL 검사를 합하면 **1,041프로세스, 1,637조건**이다. 고유 원본은 1,007개다. TOTAL 검산 코드의 재실행은 캐시만 재사용했으므로 새 native 조건을 더하지 않았다. [추출 집계](collection.json) · [TOTAL 집계](controls.json)

## 출력 스키마

JSONL 한 행은 한 원본·배치·속도·TOTAL 조합이다. `valid`가 false면 변환 입력을 학습 자료로 사용하지 않는다. `gauge_unrounded`와 `lamps`는 EASY, HARD 순서다.

| 필드 | 형태와 의미 |
|---|---|
| `easy_coordinates`, `hard_coordinates` | 게이지별 중립 입력 163개 |
| `easy_base_coordinates`, `hard_base_coordinates` | 위 입력 중 첫 73개, R 변환 입력 |
| `easy_cost`, `hard_cost` | 실제 회복·피해 비용 3개 |
| `gauge_unrounded`, `gauge_prior_r` | 최종 S와 prior R의 표시 전 EASY/HARD |
| `s_components` | EASY stars/neutral/advantage, HARD stars/neutral/advantage 순서 6개 |
| `neutral_actions` | 실제 게이지 Risk를 제거한 동작 6개 |
| `hands` | `[12,6,10]`; `[6배치,2장비,6모멘트,10동작]`으로 reshape 가능 |
| `sequence` | `[6,12]` 순서·구간 요약 |
| `radar`, `radar_before_final_rounding` | 8축 최종 표시값과 최종 반올림 직전 값; 앞 단계의 원래 반올림은 유지 |
| `gauge_path` | 실제 EASY/HARD 용량, gain, POOR, 예산, 종반 부담과 플래그 |
| 메타데이터 | 원본 식별자, 배치, 속도, 원래 TOTAL, 기본 TOTAL, 입력 수, RANK, 길이, 평균 밀도 |

163개 좌표의 인덱스는 0부터 시작한다.

| 구간 | 내용 |
|---|---|
| 0–72 | R의 게이지별 중립 좌표 |
| 73–102 | 12개 배치·장비의 평균을 `log1p`; 세 모멘트 × 10동작 |
| 103–108 | 같은 모멘트별 Effort/Endurance 최솟값의 `log1p` |
| 109–114 | 같은 모멘트별 Effort/Endurance 최댓값의 `log1p` |
| 115–150 | EASY 순서 phase 3/4/5, HARD phase 0/1/2의 `log1p` |
| 151–162 | EASY phase 3−1, HARD phase 2−0의 `log1p` 차이 |

EASY의 모멘트 순서는 Fourth, Suffix, Ending이고 HARD는 Fourth, Mean, Eighth다. 원본 손 배열의 모멘트는 Mean, Fourth, Eighth, Peak, Ending, Suffix; 동작은 Rate, Return, Separate, Pivot, Turn, Chord, Skew, Wheel, Effort, Endurance다. 각 배치에서 키보드, 비트콘 순서다.

### 새 물리 특징의 원본 추출

[export_absorbing.cpp](export_absorbing.cpp)는 위 163개·비용을 다시 계산하지 않고, 원본에서 새 중립 raw 144개와 독립/군집 각각의 EASY/HARD 8개 특징만 추가로 추출한다. 기존 캐시와 `chart, layout, rate, total`로 연결할 수 있다. 안정적인 주 표현은 각 게이지의 `[0,1,4,5]`, 즉 두 장비의 평균과 4제곱평균 네 열이다. `--paths`, `--ratio`로 적분 경로 수와 능력 격자를 지정하고 `--matrix`, `--layouts`, `--rates`, `--totals`로 같은 물리 대조를 재사용한다.

첫 4개 원본의 별도 추출은 기존 새 특징 측정의 raw 144개와 완전 일치했으며 RANK·노트 수도 163개 추출과 맞았다. Linux 프로세스 1회, 4조건, 새 적합 0이다. 이 검산 바이너리는 mask 도입 전 v2 양쪽 모드를 계산하는 소스 SHA를 보존했다. [결과와 105개 의존 파일 해시](absorption-export.json)

## 비용 분리와 TOTAL 검사

EASY 비용은 기본/실제 TOTAL 비율, 실제 gain에서의 회복 부담과 기본 gain에서의 차이, 실제/기본 EASY 용량 비율이다. HARD 비용은 실제 POOR 피해와 연속 POOR 예산만 사용한다. EASY 내부에서 HARD를 참조할 때는 기본 피해에서의 중립 HARD를 쓴다.

[verify_controls.py](verify_controls.py)는 같은 원본을 실제로 다시 측정했다. TOTAL 6부터 10,000, 50 및 피해 경계 전후, 각 원본의 기본 TOTAL 전후를 포함한다. 100개 인접 비교에서 TOTAL 50 이상 EASY가 회복 증가에 따라 오르지 않았고 HARD도 오르지 않았다. 이 중 **POOR 피해가 같은 84쌍의 HARD와 HARD 비용은 완전 동일**했다. TOTAL 50 미만의 EASY 불가 표시도 유지됐다.

전체 104조건에서 163개·73개 중립좌표, 중립 동작, 손·순서는 완전 불변이었다. 따라서 이 좌표만 사용하는 추가 잔차는 TOTAL 변화에 따른 기존 EASY/HARD 방향을 보존할 수 있다. 새로운 특징이나 새 비용 계수를 넣는 후보는 별도로 같은 검사를 받아야 한다. 레이더는 실제 Risk를 포함하므로 TOTAL 변화에 따라 달라질 수 있다. 첫 검사에서 레이더까지 불변이라고 요구한 잘못된 assertion이 실패했고, 원래 레이더 의미를 확인한 뒤 해당 요구를 제거해 같은 캐시를 재검산했다. 제품 계산을 수정하지 않았다.

현재 R/S 변환의 비용 계수는 음수가 아니며 별 눈금은 양끝 기울기로 선형 외삽한다. 별값의 강제정렬과 최종 상한은 없다. 다만 기존 `gauge47::timeline`의 재타 항은 `1/max(.035, since)`라서 35ms 아래에서 해당 항만 고정된다. 현재 입력 추출은 이 기존 동작도 그대로 보존한다. 새 고강도 특징은 이 항만으로 요구량을 설명해서는 안 되며 실제 간격에 따른 손 부담과 함께 검증해야 한다. 게임 게이지 자체의 0~100 범위와 저체력 피해 변경은 난도 점수 상한과 별개의 실제 규칙이다.

## 동결 후 BEST 확인

[evaluate_best.py](evaluate_best.py)는 후보 선발 완료와 예측 파일 SHA가 적힌 동결 파일을 확인한 후에만 적합 제외 입력을 연다. `selection_complete: true`, `predictions_sha256` 필드를 요구한다. 예측 TSV는 `md5`, `candidate_easy`, `candidate_hard` 열의 전체 2,835개다. `EASY`, `HARD`라는 열 이름도 허용한다.

```bash
python -B v53/gaugefit/native/evaluate_best.py \
  "$PREPARED" "$FROZEN_PREDICTIONS" "$FREEZE_JSON" "$PRIVATE_EVALUATION"
```

기존 `rounds/evaluate_t.py::players`로 공개 난도 차분의 Brier 여섯 그룹과 공통 선수의 쌍 순서를 계산한다. 선수 지력, 기준곡 기록 수, 공개 차분의 변별도는 복원한 `s_skill_*.npz`를 그대로 사용한다. 미공개 차분에는 개발 차분의 `s_aux_-1.npz`에서 얻은 공통 변별도를 사용한다. 선수·채보·BEST는 S와 후보에서 같다. 추가 집계는 기록 평균 및 차분 평균의 Brier와 logloss다. 기존 S의 기록 분모와 Brier가 보관값과 일치해야 끝난다.

새 선수 지력 적합, 검증 채보의 보조 정답 적합, AUC 추가는 없다. 확률·쌍 순서는 모두 BEST 선택의 영향을 받으며 실제 모든 시도의 성공률이나 장비·배치별 실측 정답으로 해석하지 않는다. 같은 사람과 채보가 반복되므로 기록 수와 쌍 수를 독립 평가 개수로 더하지 않는다. 과거에도 평가한 적합 제외 808개이며 새로 수집한 미접촉 평가군은 아니다. 이 평가기는 **준비만 했으며 선발 동결 전에는 실행하지 않았다.**

## 적합 격리의 독립 검사

[audit_training.py](audit_training.py)는 개발용 파일과 저장 계수만 읽는다. 두 분할의 S 20개 램프 모델에서 훈련 공개곡의 평균·표준편차와 훈련 공개/보조곡의 모든 커널 중심을 다시 구성해 저장값과 완전 일치했다. 검증 원곡의 보조값은 비어 있었으며 회복 이점에 해당하는 세 번째 응답의 계수는 훈련용 EASY/HARD 쌍 밖에서 0이었다. 비용의 비음수와 유한값도 확인했다. 새 적합과 outside/BEST 입력 열람은 0이다. [검산 집계](training-review.json)

### 가산커널의 독립 검산

[check_additive.py](check_additive.py)는 기존 S 커널을 유지하는 가산 방식의 수학적·구현상 성질을 대조한다. 추가 RBF에서 원점과의 값을 빼고 원점 자기값을 더한 식은 `phi(x)−phi(0)`라는 특징 벡터의 내적이다. 따라서 비음수 강도로 가중한 이 Gram과 선형 Gram을 S에 더해도 양의 준정부호를 유지한다. 세 입력 크기와 강도 0/0.25/0.85의 아홉 수치 대조에서 독립 계산식, 대칭성, 고유값 검사를 통과했다.

첫 원곡 분할의 EASY/HARD에서 기존 S 두 적합과 추가 강도 λ0 두 적합, **총 4개 램프 적합**을 실제 실행했다. 163개 기존 좌표의 평균·척도·커널 중심, alpha, 비용 계수, 표시 전 예측이 모두 완전 동일했다. `search`의 전역 kernel/learn/infer 결합을 바꾸지 않았고, 73개 좌표를 쓰는 R의 Gram도 전후 완전 동일했다. R을 다시 적합하지 않았으며 outside/BEST는 열지 않았다. 이 네 적합은 새로운 강도 후보의 탐색 횟수와 분리해 기록한다. [검산 결과와 소스 해시](additive-controls.json)

## 판정 생성과 HARD 재진입

새 흡수 특징을 검토하며 [judge_controls.cpp](judge_controls.cpp)로 기존 판정의 구조도 확인했다. 기존 contact 요구량을 `d(.11+.13b+.13r+.18k)`, 타이밍 흔들림을 `d(7+11b+9r+11k)`라 하면 각 shock `b,r,k`는 음수가 아니다. RANK 2의 good 창 100에서 둘의 차이는 `d(.04+.02b+.04r+.07k)>0`이다. RANK 3의 120에서도 모든 계수의 차이가 양수다. 따라서 `good=max(contact,jitter/goodMs)`는 contact와 같아지고 BAD 구간이 없다. RANK별 6,144개 실제 threshold 실행도 BAD 구간 수 **6,144 / 6,144 / 0 / 0**으로 이를 확인했다. 새 흡수 특징은 contact와 timing의 적분 좌표를 분리한다.

HARD의 생존 여부는 능력에 단순 단조가 아니다. 동일 33타 합성 경로의 능력 1.000에서는 최종 HP 2.05로 살아남지만, 1.005에서는 앞 판정의 개선 때문에 HP 32 경계를 넘어 완화된 피해를 늦게 받으면서 사망한다. 1.006에서는 다시 HP 32.6으로 살아남는다. 전체 판정 변화 지점을 대조한 최종 실패 해소 능력은 1.006이지만 단순 이분 탐색은 0.500000007, 5% 간격 격자는 0.520063을 반환했다. **5% 격자를 사용했다는 이유만으로 요구량 오차가 5% 이하라고 말할 수 없다.** [실행 결과와 의존 소스 해시](judgment-controls.json)

기존 `gauge47::required`가 마지막으로 관측한 실패를 추적하는 이유가 이 저체력 불연속이다. 새 특징도 전체 격자를 all-perfect까지 검사하지만 아주 좁은 재실패 구간은 놓칠 수 있다. 값은 유한 격자로 관측한 요구량 특징이며, 실제 선수의 생존 확률이나 완전한 마지막 실패 임계값으로 해석하지 않는다. 후보의 더 촘촘한 격자 및 실제 속도 대조는 별도로 필요하다.

## 동시타 순서와 물리 배치

[order_controls.cpp](order_controls.cpp)는 같은 시각의 타건들을 뒤집되 각 타건의 부하와 배정된 shock는 그대로 유지한다. HP 31.9에서 동시 GREAT/MISS를 GREAT→MISS 순으로 처리하면 HP 22, MISS→GREAT면 HP 26이다. 원본 시계에는 같은 시각 안의 실제 판정 처리 순서가 없으므로 한쪽 손부터의 고정 순서는 모델 가정이다.

block별 회전을 추가한 v2 특징의 원본 12개, 6배치·2장비·16경로를 대조했다. 각 행의 2,304개는 같은 원본의 반복 경로다.

| 모드와 게이지 | 순서 반전으로 요구량이 변한 경로 | 8개 log 특징 중 최대 절대변화 |
|---|---:|---:|
| 독립 EASY | 46 / 2,304 | 0.07037 |
| 독립 HARD | 32 / 2,304 | 0.05706 |
| 군집 EASY | 50 / 2,304 | 0.03786 |
| 군집 HARD | 18 / 2,304 | 0.03860 |

평균·4제곱평균보다 경로 표준편차와 배치 차이 특징의 변화가 컸다. 후보의 오차 이득이 작다면 이 순서 불확실성도 함께 대조해야 한다. 앞선 v1 검산은 별도로 보존했으며 최종 표에는 v2를 사용했다. fresh BMS 4개를 실제로 디코드한 뒤 레인을 옮긴 경우와 가상 Map을 적용한 경우를 비교한 48개 배치·장비 조건의 **127,440개 손 행에서 notes/work가 완전 일치**했다. [집계](order-controls.json) · [집계 코드](summarize_order.py)

별도 구현한 원래 순서의 12개 출력은 전체 추출기의 raw 144개 값과 완전 일치했다. fresh BMS 4개 중 과거 2,835개 시계에도 있는 3개는 raw 144개 모두 과거 시계에서 재생한 값과 완전 일치했다. 나머지 1개는 그 시계 집합에 없다. 비교에 공개 난도나 선수 기록을 사용하지 않았다.

## 재실행과 보존

```bash
python -B v53/gaugefit/native/build.py "$OPENLR2_SOURCE" "$PRIVATE_EXPORT" "$BUILD_PROVENANCE"
python -B v53/gaugefit/native/collect.py "$PRIVATE_ROOT" "$PRIVATE_EXPORT" "$PRIVATE_COLLECTION"
python -B v53/gaugefit/native/verify_controls.py "$PRIVATE_EXPORT" "$PRIVATE_INITIAL_INPUT" "$PRIVATE_CONTROLS"
```

후속 계산을 설치한 별도 소스 사본은 다른 바이너리·캐시 경로를 사용한다. 현재 고정된 원본 추출과 기존 S의 결과를 덮어쓰지 않는다. 컴파일 성공 전 진단 소스의 `auto` 선언 오류를 한 번 수정했으며 모델 탐색이나 적합에 포함하지 않았다.
