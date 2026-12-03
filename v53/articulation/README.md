# v53K.1 연구 빌드 · 손가락 재타와 화음 전환

[작업 기록](../../WORKLOG.md) · [인수인계](인수인계.TXT) · [사용자 판정 101개](../review/round1.txt) · [6,238개 결과표](results/charts-v53k.tsv.gz)

[J](../transfer/README.md)에서 이어서 측정 시각을 249개에서 1,188개로 늘렸다. 고표본 본검사 1,090개와 별도 상단 외삽 11개가 전부 들어 있다. 5,050개 요약행은 직전과 같다. Windows 배포판은 C로 유지했다. K.1은 C++17과 Python으로 검증한 연구판이다.

## 사람이 구별해 준 채보

주축이 확정된 97개만 1위 적중률에 넣는다. 13-06, 17-11, 23-10, 25-07의 메모는 유지했다. 복합은 지정 주축 중 하나가 1위면 적중이다. 따로 최고점의 80% 이상인 모든 축을 강축으로 본다. ‘주축만 일치’는 강축의 집합과 주축의 집합이 같은 경우다. ‘보조 허용’은 주축 전부가 강축이고 주축·보조 이외의 강축이 없는 경우다.

| 측정한 항목 | 곡군 분리 J → K.1 | 전체 학습 J → K.1 |
| --- | ---: | ---: |
| 지정 주축 중 하나가 1위 | 95 → 97 / 97 | 92 → 97 / 97 |
| 26점대 지정 주축이 1위 | 13 → 13 / 13 | 12 → 13 / 13 |
| 모든 공동주축이 강축 | 12 → 12 / 13 | 12 → 12 / 13 |
| 공동주축만 일치 | 3 → 3 / 13 | 3 → 4 / 13 |
| 주축만 일치 | 45 → 50 / 97 | 41 → 48 / 97 |
| 보조 허용 | 56 → 64 / 97 | 53 → 63 / 97 |
| 가장 낮은 주축이 모든 보조보다 높음 | 41 → 43 / 45 | 42 → 44 / 45 |
| 미지정 JACK 강축 | 18 → 7 | 18 → 8 |
| 미지정 DELAY 강축 | 10 → 8 | 11 → 8 |
| 미지정 NOTES 강축 | 9 → 11 | 9 → 10 |

주축 표를 보면서 동작 식을 설계했다. 곡군 분리는 H를 다섯 묶음으로 다시 학습한 결과이며 수동 설계 과정까지 숨긴 평가로 해석할 수 없다. 사용자가 보조로 쓰지 않은 축도 실제로 강할 수 있다.

- 05-04는 SCRATCH에서 TECH로, 07-01은 CHORD에서 JACK으로 바뀌었다. 07-01은 NOTES도 강축이나 CHORD도 여전히 강하다.
- 13-01은 DELAY 1위만 맞는다. 곡군 분리에서 NOTES·CHORD가 함께 빠지고 전체 학습에서도 CHORD를 놓친다.
- 별도 기준 예시인 Akasagarbha는 NOTES 203.07, Satori는 NOTES 733.65와 SCRATCH 660.68이다. 두 곡은 97개에 넣지 않았다.
- 분리 결과에서 비주축보다 10점 이내로 앞선 곡이 7개다. 전체 학습판에서 속도를 ±2% 바꾸면 23-02와 23-15가 지정 밖으로 바뀐다.

[각 곡의 6축 점수](results/judgments.tsv) · [가장 강한 비주축과의 점수 차](results/margins.tsv) · [분리 오차와 항목별 제거 실험](results/held-errors.tsv) · [속도 검사](results/speed.tsv.gz)

## 리커맨드 HARD와의 차이

같은 차분, 같은 두 시계, 같은 HARD 기준점에서 게임의 8축 최고점과 기준점의 차이를 비교했다. 표에는 절대오차를 사용했다. 각 집단은 서로 겹친다.

| 표본 | 개수 | 중앙값 J → K.1 | 90백분위 J → K.1 | 100점 초과 J → K.1 |
| --- | ---: | ---: | ---: | ---: |
| 고표본 전체 | 1,090 | 44.35 → 36.07 | 113.67 → 98.88 | 153 → 107 |
| 원래부터 시각이 있었던 고표본 | 186 | 51.83 → 47.82 | 121.32 → 117.70 | 34 → 29 |
| 기존 곡군 분리 | 177 | 55.49 → 50.69 | 130.05 → 131.56 | 37 → 33 |
| 추가분 중 K 학습 밖 | 436 | 47.13 → 38.16 | 117.59 → 102.32 | 64 → 48 |
| 신규 reserved 중 곡군까지 분리 | 153 | 44.14 → 36.80 | 94.15 → 83.19 | 10 → 7 |
| 기존 시각이 비어 있던 4·6·24 | 152 | 43.29 → 35.01 | 144.79 → 121.17 | 28 → 23 |
| 새 눈금을 다섯 묶음으로 분리 | 468 | 40.27 → 34.71 | 105.84 → 97.73 | 55 → 43 |

**이전 파일과의 차이**가 크다. 옛 J 표에는 고표본 904개의 요약 추정치가 섞여 있었다. 그 표로는 100점 초과가 79개, 같은 원본으로 J를 실행하면 153개다. 이번 표의 107개는 이전 파일보다 28개 많다. 원본끼리 비교하면 63개가 100점 안으로 들어오고 17개가 새로 벗어났다. 전체 688개가 개선되고 375개가 악화했으며 27개는 같았다.

K 눈금의 468개 394곡군은 기존 시각, 사용자 판정·별도 예시, 4·6·24 및 reserved와 곡군을 분리했다. I·J에서 요약 자료를 사용한 이력이 있는 632개는 별도 표시했다. 4·6·24의 고표본 152개 중 110개에도 그 이력이 있다. 신규 reserved 153개는 이전 보정에 사용한 적이 없고 추가 학습 곡군과도 겹치지 않는다. 이 153개에서 곡군을 함께 뽑아 4,000회 재표집한 평균절대오차 변화는 −6.48점이고 95% 구간은 −9.91~−3.12점이다. 이탈률 변화의 구간은 −6.04~+1.86%p라 양쪽 방향을 모두 포함한다.

기존 OJ5 최상단 근사군과 OJ6·7 제외 기준을 유지했다. 별도 26.xx 고표본 11개의 외삽 중앙값은 39.05 → 25.88점이고 이탈은 3 → 2개다. 6점대는 48개 중 과대 15개, 21점대는 93개 중 과소 9개가 100점을 넘는다. 기존 분리 177개에서 13-01, 07-07, 05-13의 과대는 각각 283.97, 252.34, 240.98점이다.

[고표본 1,090곡과 실제 기록](results/high-support.tsv) · [HARD 3~26 구간별 결과](results/bands.tsv) · [별도 26.xx](results/upper26.tsv) · [계산 결과](results/summary.json) · [곡군 재표집](results/diagnostics.json)

## 타건과 숫자의 연결

1. [Etterna 대조 기록](../etterna/README.md)을 이어 썼다. NOTES는 Jumpstream·Handstream, DELAY는 비트를 쪼갠 Stream, CHORD는 Chordjack, JACK은 나머지 Jack·Jackspeed를 뜻한다. TECH와 SCRATCH도 분리해 복합 주축을 본다.
2. [손동작 측정](articulation.hpp)은 가운데 건반을 어느 손이 담당하느냐에 따라 3+4와 4+3 배치를 반씩 반영한다. 직전 타격, 같은 손가락이 실제로 복귀한 간격, 주변 손가락의 변화, 여러 타격의 누적을 함께 읽는다. 스크래치를 지운 건반 시계와 원래 시계를 분리한다. 실제 장비·운지·실수 시각을 관측한 자료는 없다.
3. 고정된 화음에서 이웃 손가락 하나만 떼는 동작을 TECH로 측정한다. 한 손이 서로 겹치지 않는 두 화음을 갈아 쥐면 NOTES에 더한다. DELAY는 단노트 교대 근거를 확인한다. 같은 한 손가락의 직접 재타, 남은 부하와 복귀 주기 변화는 JACK에 기여한다. CHORD는 기존 J의 화음 재타 판정을 유지한다. SCRATCH는 기존 키보드·비트콘 동시 동작에 스크래치 간격 변화의 누적을 더한다.
4. K.1에서 양 끝점이 각각 단일 건반이고 그 사이에 반대 손만 움직인 연타를 따로 인식한다. 고정 화음의 일부를 잘못 세지 않는다. [72개 대조](results/alternating.tsv)에서 반대 손을 지운 동일 간격의 단일 잭을 기준으로 계수를 정했다. 이전 보정 모델을 고정했으며 K와 K.1의 1,188개 원속 표시점수는 동일하다.
5. [공통 단위 학습](price_k.py)은 타건 압력 24개와 동작·주기·변화 96개로 게임의 점수 단위를 보정한다. 회귀 목표에만 최고점을 사용한다. [실시간 계산](points_k.hpp)은 곡명, MD5, HARD, 사용자 지정축, 다른 축의 출력에 접근하지 않는다. 같은 보정 단위를 각 축에 독립 적용한다. 520점부터 적용 폭을 줄여 780점 이상에서 부모 눈금을 유지한다. 각 축이 증가할 때 변환 기울기가 양수인 범위를 코드에서 확인한다. 모든 축을 일정한 합계에 맞추지 않는다.
6. TOTAL은 J의 회복 비용을 유지했다. 저TOTAL 고표본 16개는 이탈 4 → 3개이지만 중앙값은 49.65 → 52.94점으로 악화했다. [공통 플레이어 5쌍](results/paired-risk.tsv)에서 한쪽만 클리어한 인원이 보여 준 난도 방향과 J·K 모두 4쌍이 일치했다. 장비와 개인차를 통제한 인과 실험으로 볼 수 없다.

1,188개에서 스크래치 제거 시 건반 5축 불변, 좌우 반전 시 6축 불변, 2% 감속보다 2% 가속의 최고점이 떨어진 경우는 0개다. 속도 변화로 주축이 바뀐 차분은 49개이고 원래 249개에서는 12 → 16개로 늘었다. 이 수치는 두 속도의 비교에 한정된다. 합성 20개, 연결 90쌍, 기존 동작 46+12+24개, 새 동작 15쌍과 5개 지속 길이, 독립 관측 증가 92,544회, 게임 검사 3종과 캐시 3조건을 검사했다.

[단일 재타 원인 분석](results/jack-audit.tsv) · [같은 타수의 동작 대조](results/motor-pairs.tsv) · [0.075~90초 연타](results/duration.tsv) · [곡 전체의 반복 가설](results/repeats.tsv) · [각 차분의 동작 입력](results/signals.tsv.gz)

## 재현

저장소 루트에서 실행한다. 원본 BMS 없이도 기존 249개와 새 939개의 시계, 점수표, 분리 평가를 확인할 수 있다. Python 표준 라이브러리만으로 가능한 첫 확인은 다음과 같다.

```sh
P=v53/articulation
sha256sum -c v53/transfer/SHA256SUMS.txt
sha256sum -c "$P"/SHA256SUMS.txt
python "$P"/archive_check.py
```

[J의 재현 절차](../transfer/README.md)에 따라 native-D, native-J, measure-I, measure-J, replay-J를 준비한다. 검산에는 Python 3.12.16, NumPy 2.3.5, SciPy 1.17.0, scikit-learn 1.8.0, GCC 14.2.0과 SQLite 3을 사용했다.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
P=v53/articulation
compile_k() { c++ -std=c++17 -O2 -Inative-D/LR2/chart_radar -Iv53/transfer -Iv53/concurrent -Iv53/recovery_hand -Iv53/gesture -Iv53/independent "$@"; }
compile_k "$P"/replay.cpp -o measure-K
python "$P"/timeline_k.py
python "$P"/audit_k.py
python "$P"/price_k.py ./measure-K ./replay-J
compile_k -DFITTED "$P"/replay.cpp -o replay-K
python "$P"/contrasts_k.py ./measure-K ./replay-K
python "$P"/bridge_k.py ./measure-K ./replay-K
python "$P"/recheck_k.py K.npz ./measure-K ./replay-K ./replay-J ./measure-J ./measure-I
python "$P"/report_k.py K.npz
python "$P"/diagnose_k.py
```

recheck_k.py가 K.npz를 쓰기 전에 C++·Python의 모든 점수와 구버전 분리 결과 및 보정 계수를 대조한다. 원본이 없는 환경에서 report_k.py는 보존된 속도 검사표의 원속을 대조하고 기존 좌우 반전·변속 통계를 유지한다. 전체 속도·원본 재검사는 아래 별도 단계에 있다.

```sh
cp -R native-J native-K
python "$P"/install.py native-K
R=native-K/LR2/chart_radar
build_k() { c++ -std=c++17 -O2 -I"$R" "$@" -lsqlite3; }
build_k -DDIRECT_ONLY v53/independent/ablate.cpp -o direct-K
python "$P"/check_k.py ./direct-K
build_k "$P"/isolation.cpp -o isolation-K
./isolation-K
build_k v53/transfer/clock_check.cpp -o clock-K
./clock-K
build_k "$P"/catalog_check.cpp -o catalog-K
mkdir -p table-K
gzip -dc "$P"/results/charts-v53k.tsv.gz >table-K/charts-v53k.tsv
./catalog-K table-K
for n in separation_check grip_check v47_runtime_check
do
    build_k "$R/tests/$n.cpp" -o "$n-K"
    "./$n-K" "$n-K-cache"
done
```

다음 단계는 파일명이 소문자 MD5인 1,188개 원본이 별도 폴더 verified-bms에 있을 때만 수행한다. 원본은 배포하지 않는다. 시각을 다시 추출할 때만 extract.cpp와 timeline_k.py의 original, gaps, sample, upper 인수를 사용한다. 게임 테스트는 빈 캐시, 확정표, 낡은 요약표에서 원본 채점과 재시작을 모두 확인한다.

```sh
compile_k "$P"/extract.cpp -o extract-K
./measure-K verified-bms/*.bms >direct-inputs.tsv
./replay-K verified-bms/*.bms >direct-scores.tsv
python "$P"/recheck_k.py K.npz ./measure-K ./replay-K ./replay-J ./measure-J ./measure-I direct-scores.tsv direct-inputs.tsv
build_k "$P"/sensitivity.cpp -o speed-K
./speed-K verified-bms/*.bms >speed-K.tsv
python "$P"/report_k.py K.npz speed-K.tsv
python "$P"/diagnose_k.py
build_k v53/independent/ablate.cpp -o pairs-K
./pairs-K verified-bms/*.bms >pairs-K.tsv
build_k v52/replay_one.cpp -o game-K
python "$P"/check_k.py ./direct-K --pairs pairs-K.tsv --game ./game-K verified-bms
python "$P"/archive_check.py
```
