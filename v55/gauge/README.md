# v55 게이지: 대표 오차에서 시작한 5회차 실제 학습

**대표 10곡을 원본·공개 리커맨드·보유 BEST 근거로 확인하고, 서로 다른 4후보와 그 결과를 반영한 안정화 1후보를 실제 재학습했다. 다섯 후보 모두 고정한 전체 판정표를 통과하지 못해 배포 v54의 S 게이지를 유지한다.** 제품 계수·캐시·카탈로그 변경은 없다.

새 후보 lamp 적합은 **100회**, 기준 S 재현 20회와 R 재현 50회를 포함한 실제 적합은 **170회**다. 한 lamp 모델 내부의 robust 반복이나 EASY 회복 보조 head는 별도 적합 수로 세지 않았다. outside 808 및 새 BEST 정확도 평가는 0회다. [실제 실행 집계](execution.json) · [170개 완료 사건 대장](fit-ledger.tsv) · [최종 비교](comparison.json)

## 기준과 사전 고정

제품 기준은 `adc7813`에 보존된 v54이며, Windows 빌드 소스는 `887dbc5`다. 게이지는 기존 S 입력·계수 그대로다. 원곡 경계를 교정한 개발 **2,023차분·1,394원곡군**, EASY 참조 987개·HARD 977개·두 값이 모두 있는 격차 977개를 모든 후보와 기준에 동일하게 사용했다. 각 후보는 두 원곡군 분할에서 각각 5-fold로 다시 적합했다.

2026-12-05 **21:48:19 KST**에 처음 규약을 동결했다. 공통 규약에 없던 `baseline_exact` 집합의 개별 0오차 보존 조건은 후보 적합·후보 결과 열람이 모두 0인 **21:51:01 KST**에 정정했다. 이 집합은 진단으로만 남기되 전체·구간 분모에서는 그대로 유지한다. 원문과 정정 사유·양쪽 SHA를 보존했다. 다른 비악화 조건을 결과에 맞춰 완화하지 않았다. [최종 규약](protocol.json) · [초기 원문](protocol.initial.json) · [후보 전 정정](protocol-amendment-1.json)

각 split마다 다음 조건을 모두 적용한다.

- EASY·HARD·격차의 전체와 사전 고정 구간별 MAE, p90, 최악 오차가 커지지 않아야 한다.
- 기준 S 잔차의 부호로 고정한 저평가·고평가 집합의 MAE가 커지지 않아야 한다. 후보 부호로 분모를 다시 나누지 않는다.
- 각 lamp의 고정 집합별 엄격 적중 수 및 EASY/HARD 동시 적중 수가 줄지 않아야 한다.
- 실수 비교 epsilon은 `1e-9`, 정수 적중 수 감소 허용은 0개다. 두 split 평균으로 한 split의 실패를 상쇄하지 않는다.
- MD5 순서·행 수·두 lamp 예측의 유한성을 먼저 강제한다. NaN·Inf·누락 행을 빼고 평균을 내지 않는다. 빈 구간은 미검증이다.

오차는 기존 표시와 같은 0.01 단위 반올림으로 계산한다. 격차는 HARD 잔차−EASY 잔차이며 난도 구간은 HARD 참조에 귀속한다. 25 미만은 절대오차 `<0.30`, 25~28은 `<0.20`이 엄격 적중이다. 28 초과도 MAE·꼬리에는 포함하며 엄격 적중의 분모에서만 뺀다. [분모와 기준 성적](baseline-metrics.json) · [평가 구현](evaluation.py)

| 참조 구간 | EASY | HARD | 격차 |
|---|---:|---:|---:|
| 1 미만 | 32 | 0 | 0 |
| 1~3 미만 | 95 | 4 | 4 |
| 3~5 미만 | 92 | 49 | 49 |
| 5~15 미만 | 377 | 372 | 372 |
| 15~23 미만 | 275 | 313 | 313 |
| 23~25 미만 | 88 | 135 | 135 |
| 25~26 미만 | 20 | 62 | 62 |
| 26~28 이하 | 8 | 41 | 41 |
| 28 초과 | 0 | 1 | 1 |

두 분할은 같은 곡을 다시 나눈 개발 비교다. 위 수를 두 배의 독립 표본으로 세지 않는다. EASY 26 이상은 8개, HARD 28 초과는 1개뿐이므로 극단 구간 일반화를 입증하지 못한다. 리커맨드 수치 구간을 Overjoy 표 등급과 동일시하지 않는다.

## 대표곡 선정과 실제 동작 근거

대표는 기준 S의 두 OOF에서 같은 방향으로 틀리고, 실제 배포 S도 같은 방향으로 0.5 이상 어긋나는 차분 중에서 골랐다. 다섯 넓은 구간에서 저평가·고평가를 하나씩, 같은 원곡군은 하나만 허용했다. **v53→v54 점수 변화량이나 높은 점수 자체는 선정에 쓰지 않았다.** 이후 후보 선택에 사용했으므로 이 10곡은 독립 검증곡이 아니다.

모두 MD5·SHA-256으로 원본을 확인했다. 보유 BEST는 합계 **59,166개 관측**이다. 이는 플레이어별 최고 램프이며 독립 시도 횟수가 아니다. 장비·배치가 알려져 있지 않으므로 임의로 조건을 붙이지 않았고, 해당 램프 비율을 절대 난도 정답으로 새로 만들지 않았다. 각 참조·예측·램프 집계와 원본은 비공개 경로에 있다. [선정 규칙·지문](representatives.json) · [원본 동작 집계](source-motion.json)

| 대표 | 선정 방향 | 원본에서 확인한 내용 |
|---|---|---|
| cadence [29Another] | 낮은 구간 EASY 저평가 | TOTAL 300, BPM 180, 1,976 head. 같은 레인 100ms 이하 재입력 26회와 후반 타건을 확인했다. |
| ブクレシュティの人形師 -GIL- | 낮은 구간 HARD 고평가 | TOTAL 400, BPM 147. 최고 1초 44 head에 비해 최고 4초는 82 head로 짧은 집중과 지속을 구분할 필요가 있다. |
| ★SweeT DiscoverY★ (AFOTHER) | 중간 EASY 저평가 | TOTAL 770, 실제 head 시점 BPM 45~180, 변속 4회. 고TOTAL의 회복과 읽기 전환이 함께 존재한다. |
| Liberte-SuperSaw Epic mix- -ANOTHER- | 중간 HARD 고평가 | TOTAL 100, 최고 1초 26 head, 후반 최고 구간. 낮은 TOTAL만으로 다른 저TOTAL 차분과 같은 손동작이 되지 않는다. |
| Gun to Childhead | 중상위 EASY 저평가 | 1,157 head 중 스크래치 557개. LN 77개 중 스크래치 LN 46개, 스크래치 유지 7.17초와 그 안의 건반 head 31개를 확인했다. |
| Milly Barll | 중상위 EASY 고평가 | TOTAL 340, 최고 4초 166 head, 마지막 8초 291 head. 후반 집중이 있으나 이를 절대 클리어 정답으로 바꾸지 않는다. |
| Heart To Heart -collect sky blue- [S-KF] | 높은 구간 EASY 저평가 | TOTAL 66, 1,668 head, 같은 레인 100ms 이하 재입력 78회. 회복 여유와 재입력 부담을 함께 살핀다. |
| volcanic | 높은 구간 EASY 고평가 | TOTAL 1000, 5,196 head, 최고 4초 275 head와 마지막 8초 305 head. 큰 물리 부하와 높은 회복량이 공존한다. |
| 千年女王[SHD] | 26 이상 EASY 저평가 | 유효 LN 862개, 레인별 유지 합계 231.75초. head 시점 BPM 25~179, 플레이 구간 STOP 합계 2.22초다. |
| compressed eyes -XaaaCi- | 26 이상 EASY 고평가 | TOTAL 1111, 최고 4초 298 head, 마지막 8초는 17 head. 실제 head 시점 BPM 62~124이며 읽기 변화와 회복 위치를 구분한다. |

같은 레인 100ms 이하 재입력 수는 명시한 시간 진단량이다. 이를 모든 JACK·짤연타의 완전한 분류로 쓰지 않는다. LN 유지 시간은 레인별 합계여서 곡 길이보다 클 수 있다.

S에는 이미 전체·후반·suffix 손부담, 스크래치, 회복 및 게이지 경로가 있다. 이번 가설은 TOTAL이나 후반 관측이 전혀 없다는 주장이 아니다. 중립 163좌표와 실제 게이지 비용 3열 사이의 **학습된 환산 관계**를 제한된 범위에서 시험했다. 특히 긴 LN과 스크래치 유지 중의 세부 손가락 점유를 새로 복원해 전 표본에 추가한 것은 아니다. 이 원인은 미해결로 남겼다.

## 네 가지 사전 후보와 결과

1. **MARGIN:** EASY의 시작 20→종료 80을 기준으로, 한 MISS가 잃는 `4.8 + 성공 회복량`에 대한 완벽 진행의 회복 여유를 추가 비용 기저로 사용했다. 낮은 TOTAL 근처의 곡률을 시험하며 기존 3열을 보존한다. 이는 시간 순서·바닥·상한을 모두 반영한 실제 허용 MISS 수가 아니다. 원래 게이지 시뮬레이션의 clamp를 바꾸지 않았다.
2. **MOTION_COST:** 실제 signed 게이지 비용과 버스트·재입력·스크래치 손부담의 상호작용을 비용 회귀에 추가했다. 여섯 배치를 평균하되 키보드·비트콘은 별도 특징으로 유지한다. 원래 signed 3열은 그대로이고, 추가 가격은 NNLS 비음수 계수다. 높은 TOTAL의 회복 이득을 양수화해서 지우지 않으며 nominal 비용 0에서는 추가 비용도 0이다. 이전 joint-layout의 kernel 특징 실험과는 적용 위치가 다르다.
3. **RECOVERY_LINK:** EASY/HARD 격차를 설명하는 회복 head의 학습 변환만 log→inverse-softplus로 바꿨다. 출력 softplus는 양수이고 높은 쪽에서 선형으로 계속 증가한다. 점수 소프트캡이 아니다. 기존 손동작·중립 입력·blending·커널·ridge는 유지했다.
4. **MARGIN_LINK:** 결과를 보기 전에 명세한 1+3의 정확한 조합이다. 앞 결과에 맞춰 강도나 계수를 조정하지 않았다.

| 후보 | EASY MAE | HARD MAE | 격차 MAE | 두 split 엄격 적중 합 | 판정 |
|---|---:|---:|---:|---:|---|
| 기준 S | 0.934807 | 0.805727 | 0.773634 | 1052 | 유지 |
| MARGIN | 0.933080 | 0.805727 | 0.772231 | 1051 | 기각 |
| MOTION_COST | 0.928121 | 0.802149 | 0.767032 | 1053 | 기각 |
| RECOVERY_LINK | 0.929807 | 0.805727 | 0.768490 | 1046 | 기각 |
| MARGIN_LINK | 0.928612 | 0.805727 | 0.767477 | 1047 | 기각 |
| 적응 5회차 MOTION_SUPPORTED | 0.930973 | 0.805701 | 0.769923 | 1048 | 기각 |

MAE는 두 split 평균이다. 엄격 적중 합은 같은 곡의 반복 평가를 합친 수이며 독립 표본 수가 아니다. 전체·방향·구간별 값과 모든 실패 항목은 [전체 표](comparison.bands.tsv)와 `results/*_comparison.json`에 있다.

- MARGIN은 split0 EASY MAE가 0.928440→0.928541로 커졌고, split1 EASY 엄격 적중은 248→246이었다.
- MOTION_COST는 평균 세 오차와 엄격 적중 합이 개선됐지만, split0 EASY p90 2.000→2.022, 최악 6.58→6.65, 엄격 적중 262→256, 격차 최악 7.99→8.05로 실패했다.
- RECOVERY_LINK는 split0 EASY p90 2.000→2.044 및 엄격 적중 262→253, split1 EASY 최악 6.90→7.03으로 실패했다.
- MARGIN_LINK는 split0 EASY p90 2.000→2.034 및 엄격 적중 262→254, 격차 p90 1.604→1.620으로 실패했다.

## 앞 결과를 반영한 5회차

MOTION_COST의 실패를 조사했다. 각 훈련 fold의 HARD 학습 행은 약 1,300개지만 실제 HARD 비용이 0이 아닌 차분은 **10~15개**였다. 새 활성 비용 열 12개의 유효 지원수는 **1.46~3.23개**에 불과했다. EASY의 새 열도 유효 지원수는 46.89~226.20개였다. split0 HARD에서 잃은 엄격 적중 7개 중 6개는 실제 비용이 0인 일반 차분이었다. 희소 비용 추정이 함께 재적합되는 kernel 계수에 영향을 주는 경로를 확인할 필요가 있었다.

훈련 마지막 잔차로 계산한 robust 대각 가중치 2 초과 건수는 두 split·다섯 fold를 합쳐 EASY S 2311→MOTION_COST 2306, HARD 131→134였다. 이 수는 반복 훈련 행을 합친 진단이며 마지막 optimizer에 실제로 사용된 직전 가중치를 복원한 값은 아니다. 이를 근거로 robust가 단독 원인이라고 단정하지 않고, 기존 robust를 그대로 둔 채 새 비용 열의 안정화만 분리했다. [원인 분석](adaptive-diagnosis.json)

**21:59:57 KST**, 해당 후보 적합·결과가 0인 상태에서 [추가 규약](adaptive-protocol.json)을 동결했다. 훈련 설계 열 `c`의 유효 지원수를 `(Σc²)²/Σc⁴`로 정의하고 새 비용 계수의 L2 대각 벌점을 `훈련행수 / max(1, 유효지원수)`로 정했다. 원래 3열 벌점은 1 그대로다. 직접 head는 해당 훈련행의 F, paired 회복 head는 paired 훈련행의 asinh(F)에서만 계산한다. 검증 오차나 MD5별 가중치는 사용하지 않았다.

MOTION_SUPPORTED는 HARD의 희소 상호작용을 강하게 안정화했지만, split0 EASY 엄격 적중 262→254와 격차 최악 **7.99→8.49**, split1 HARD 엄격 적중 261→260으로 실패했다. 평균 개선을 이유로 이 악화를 허용하지 않았다.

## 대표곡 변화와 절대 정밀도

| 후보 | 대표 10곡 중 개선 | 악화 | 표시 기준 동일 | 대표의 평균 절대오차 변화 |
|---|---:|---:|---:|---:|
| MARGIN | 2 | 3 | 5 | −0.0115 |
| MOTION_COST | 8 | 1 | 1 | −0.1550 |
| RECOVERY_LINK | 4 | 4 | 2 | −0.0360 |
| MARGIN_LINK | 5 | 3 | 2 | −0.0535 |
| MOTION_SUPPORTED | 6 | 1 | 3 | −0.0585 |

대표 선정 시 지정한 lamp의 두 split 평균 절대오차를 비교했다. **모든 대표곡이 개선된 후보는 없다.** 대표 8곡이 나아진 MOTION_COST도 전체 필수 조건에서는 실패했다. 개별 참조·예측 원장은 저장소 밖에 있고 공개 파일에는 이 집계와 SHA만 있다.

현재 유지하는 S의 엄격 적중은 다음과 같다. 25 미만 `<0.30`, 25~28 `<0.20`이라는 사용자 정밀도 목표는 여전히 미달이다. HARD 28 초과 1개는 아래 엄격 분모에서 제외하지만 위 MAE에는 포함한다.

| split | lamp | 25 미만 엄격 적중 | 25~28 엄격 적중 |
|---|---|---:|---:|
| 0 | EASY | 252/959 | 10/28 |
| 0 | HARD | 242/873 | 39/103 |
| 1 | EASY | 240/959 | 8/28 |
| 1 | HARD | 229/873 | 32/103 |

## 실행·입력·제품 경계

[학습 중심 검산](training-check.json)에서 저장된 S/후보 **120 lamp 모델**의 mean·scale·kernel center를 각 훈련 fold만으로 재구성해 모두 정확히 일치시켰다. R 50회는 별도 실제 적합 사건으로 집계되며, 이 중심 검산의 120개에 포함하지 않았다. 보조 정답의 검증 fold는 가려져 있고 원곡군 교집합은 없다.

[native 기준 대조](baseline-native.json)는 대표 원본 10개에서 S와 최종 v54의 입력·비용·게이지 경로·원시 예측·표시가 exact임을 확인한다. 보관된 학습 좌표와 원본 직접 재파싱까지 exact인 것은 아니다. 그 차이는 최대 입력 0.00068214, 원시 lamp 0.00310331이며 대표의 표시 20값은 모두 같다. 모든 OOF 기준·후보는 같은 고정 학습 좌표를 사용한다.

초기 4후보 단계는 후보 80+S 20+R 30=130회다. 계획 120회와의 차이인 R 10회는 후보 전 규약 정정으로 캐시의 출처 지문이 바뀐 재현이다. 적응 5회차는 후보 20+새 출처 캐시의 R 20=40회다. 이 추가 재현을 새 후보 수로 부풀리지 않았다. 깨끗한 새 작업사본에서 최종 규약만 재생하면 이 역사적인 추가 R 10회까지 동일하게 발생할 필요는 없다.

개발 gate 통과 후보가 없어, 후보의 outside808/BEST 최종 성적, native 제품 내보내기, 여섯 배치×두 장비의 새 후보 속도·TOTAL 회귀, 새 Windows 빌드는 수행하지 않았다. 기존 제품과 과거 공개 기록은 그대로다. 입력의 [정적 비용 검산](input-checks.json)은 이러한 미실행 제품 검증을 대신하지 않는다.

## 재현 코드와 실행 순서

- `representatives.py`: 고정 S 잔차로 대표 선정, 원본 지문과 선택된 BEST 근거 확인.
- `freeze.py`, `evaluation.py`: 분모·구간·방향·실패 처리와 판정표. 이미 동결된 규약은 덮어쓰지 않는다.
- `objectives.py`, `run.py`: 사전 4후보 및 변경 없는 R/S 기준 적합.
- `adaptive_diagnosis.py`, `supported_cost.py`, `run_supported.py`: 앞 실패의 원인 분석과 훈련 지원수에 따른 단일 적응 후보.
- `compare.py`, `summarize.py`: 같은 분모의 상세 평가 및 공개 집계.
- `source_motion.cpp/.py`, `verify_baseline.py`: 원본 동작 진단과 실제 S/v54 기준 경로 확인.
- `check_training.py`, `execution.py`: 훈련행 경계 확인과 실제 완료 사건 대장.

아래는 이번 실행의 호출 형태다. 기존 결과를 보존하려면 별도 작업사본과 새 비공개 결과 폴더에서 재현한다. 원본·개인 기록·보조값·checkpoint는 Git 밖에 둔다.

```bash
python3 -B v55/gauge/run.py "$PREVIOUS/dataset-corrected" "$PRIVATE/fits" --name S --split 0 --output v55/gauge/results
python3 -B v55/gauge/run.py "$PREVIOUS/dataset-corrected" "$PRIVATE/fits" --name S --split 1 --output v55/gauge/results
for model in MARGIN MOTION_COST RECOVERY_LINK MARGIN_LINK; do
  for split in 0 1; do
    python3 -B v55/gauge/run.py "$PREVIOUS/dataset-corrected" "$PRIVATE/fits" --name "$model" --split "$split" --output v55/gauge/results
  done
  python3 -B v55/gauge/compare.py "$PREVIOUS" "$PRIVATE" --name "$model"
done
python3 -B v55/gauge/adaptive_diagnosis.py "$PREVIOUS" "$PRIVATE"
for split in 0 1; do
  python3 -B v55/gauge/run_supported.py "$PREVIOUS/dataset-corrected" "$PRIVATE/fits" --name MOTION_SUPPORTED --split "$split" --output v55/gauge/results
done
python3 -B v55/gauge/compare.py "$PREVIOUS" "$PRIVATE" --name MOTION_SUPPORTED --candidate-protocol v55/gauge/adaptive-protocol.json
python3 -B v55/gauge/check_training.py "$PREVIOUS" "$PRIVATE"
python3 -B v55/gauge/summarize.py "$PREVIOUS" "$PRIVATE"
```

`PREVIOUS`는 v54에서 복원한 `gaugefit-private`, `PRIVATE`는 이번 `v55-private/gauge`에 해당한다. 새 원본이나 참조 판본을 도입하면 이 고정 비교에 섞지 않고 기준과 후보를 같은 새 판본에서 다시 계산해야 한다.

`execution.py "$PRIVATE"`는 이번 역사적 실행의 완료 사건을 검산하는 명령이며, S 20·R 50·후보 100회를 명시적으로 확인한다. 최종 규약만 사용하는 깨끗한 재실행에서는 규약 정정 전후의 추가 R 10회가 없을 수 있으므로 이 역사 대장 검산 명령을 적용하지 않는다. 새 실행의 실제 적합 수는 그 실행에서 생성된 사건 원장으로 별도 집계해야 한다.
