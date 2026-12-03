# v53I 연구 빌드 · 한 손가락을 반복하면서 다른 동작을 바꾸는 부담

[H](../recovery_hand/README.md)에서 이어서 [사용자 판정 101개](../review/round1.txt)와 기존 6,238개 실측을 보존했다. 249개에만 실제 누르는 순서가 있다. 5,989개 임시행은 H와 바이트 단위로 같고 원본을 읽을 때 게임이 다시 계산한다. Windows 배포는 C다. 이 폴더에는 C++17 연구 코드와 7키 내장표, 측정 자료가 있다.

## 실제 타건을 다시 본 결과

[접촉 진단](results/contacts.tsv) · [추가 관측 249개](results/signals.tsv) · [건반별 기여 시점](results/events.tsv)

* **25-12**에서 스크래치 147회가 모두 건반과 동시에 나온다. 125.8728 → 125.9404 → 126.0080초에는 1346 → 1 → 17 세 타 모두 스크래치가 붙는다. 1번 손가락은 67.57ms마다 다시 누르고 나머지는 빼거나 옮겨야 한다. 1번의 누적 제곱합 중 상위 다섯 전환이 49.23%다. 이 부담을 더하면 전체 학습 SCRATCH가 595.13 → 1020.69가 된다. 주축 판정은 맞지만 폭은 불확실하다. 관측값이 반응식 중간값 80을 넘는 원본은 249개 중 2개뿐이다.
* **09-07**은 70.7407초부터 13 → 13+S → 46 → 135+S다. 1·3은 185.19ms마다 돌아오고 46은 그 사이에 낀다. 한 건반이 짧은 간격으로 계속 붙어야 커지는 동시부담은 0.7038에 그쳤다. 실제 판정 JACK+SCRATCH와 달리 모델은 NOTES다. 양손이 다른 박을 유지하는 부담과 재타 직후의 손 벌리기를 더 확인해야 한다.
* **03-01·03-15**는 스크래치가 233회·188회지만 양쪽 바깥 3키에서 동시 건반과 직전 또는 직후의 같은 건반이 120ms 안에 만난 횟수가 둘 다 0이다. 두 곡 모두 SCRATCH 1위에서 NOTES 1위로 바뀌었다. 120ms는 이 표에서 원인을 찾을 때만 쓴 구간이다.
* **26-06**에는 이 조건이 216회나 있다. 그러나 스크래치 394간격 중 329개가 약 392ms다. 스크래치 속도가 바뀌는 가운데 한 건반을 반복하며 화음이 바뀌는 정도는 25-12의 207.28에 비해 25.43이다. 동시부담을 더하면 SCRATCH 502.01 → 506.40이다.

[trace_i.py](trace_i.py)는 보존된 마이크로초 순서만 사용해 C++의 동시부담을 별도로 재구성한다. 249개 모두 소수 넷째 자리까지 대조했다. events.tsv의 row는 원래 시각열의 0부터 시작하는 행 번호이며 t_us는 해당 시각이다. share는 가장 크게 누적된 한 건반에서 해당 전환이 차지하는 제곱합 비율이다. 플레이어별 운지, 장비, 스크래치 방향, 실제 실수율은 기록돼 있지 않다. 같은 레인을 같은 손가락이 담당한다는 근사를 쓴다.

## 계산

[동작 관측](together.hpp) · [독립 채점](points_i.hpp) · [압력 회귀](calibrate.py) · [40개 후보](results/pressure-cv.tsv)

H의 각 축 200개 입력과 계수를 보존했다. 건반 전용 시각에서 NOTES는 공유 건반 없이 3키 이상 손 모양이 오가는 흐름, DELAY는 잘게 나뉘어 돌아오는 건반의 속도와 규칙성, JACK은 한 행 사이로 복귀하는 한 건반의 연쇄, CHORD는 공유 키가 있는 큰 화음의 변화와 남는 손가락의 교체를 추가한다. TECH는 H의 손가락 분리·묶음·박자 관측을 유지한다. SCRATCH는 전체 입력 시각에서 각 건반의 재사용, 스크래치가 함께 눌린 이력, 스크래치 간격 변화가 그립 교체 시점에 겹치는 정도를 누적한다. 리듬 어긋남의 별도 관측은 공동주축 포착을 떨어뜨려 진단에만 쓴다.

동작은 매 타의 시간차에 따라 이어진다. 0.5초, 6초, 30초 같은 길이로 패턴 종류를 정하지 않는다. 별도의 점수 눈금에서는 기존 건반 압력 8종의 1·4·12초 최댓값을 사용한다. 짧은 시작 구간은 빈 시간으로 분모만 맞춘다. 이후 구간이 늘어도 앞에서 기록한 압력 최댓값이 희석되지 않도록 했다.

새 눈금에는 원본 시각 249개와 같은 곡군을 모두 제외한 개발 자료 632개를 썼다. 곡군 5분할에서 압력 단독 중앙절대오차가 가장 작은 비음수 회귀를 선택했다. log1p에 지수 2.5, 정규화 0.0001을 썼다. 분리 예측 95백분위 766.75부터 참조 압력은 학습 표적 최대 801.25에 부드럽게 접근한다. 각 건반 축은 자기 점수와 이 물리량으로만 단위를 맞춘다. 로그 배율의 절댓값은 최대 0.128이다. 축 점수 자체에는 이 상한이 없다. 판정표, 곡명, MD5, HARD, 최고 축, 타 축 점수는 추론식에 들어가지 않는다. STAMINA·SOF-LAN·TOTAL 위험·EASY/HARD 값은 유지한다.

## H와 I 비교

[개별 판정](results/judgments.tsv) · [비교 집계](results/summary.json) · [곡군 분리 177개](results/held-scale.tsv)

주축이 확정된 97개에서 1위가 지정 주축 중 하나이면 적중이다. 13-06·17-11·23-10·25-07은 주축을 확정하지 않았다. 강축은 이전과 같이 해당 곡의 6축 최고점의 80% 이상이다. 이 비교 기준은 점수 계산에 쓰이지 않는다. 5분할마다 같은 곡군을 제외해 H를 다시 학습하고 각 행에서 저장된 H 점수와 일치하는지 확인했다. I의 동작과 계수 후보를 고를 때 사용자 판정, 177개 오차 및 26.xx 결과를 반복해서 봤다. 새 곡에서의 정확도는 별도 검증이 필요하다.

| 지표 | 곡군 분리 H → I | 전체 학습 H → I |
| --- | ---: | ---: |
| 1위 적중 | 83 → 90 / 97 | 83 → 87 / 97 |
| 26점대 1위 | 12 → 13 / 13 | 12 → 12 / 13 |
| 공동주축 모두 강축 | 6 → 10 / 13 | 10 → 10 / 13 |
| 공동주축만 정확히 강축 | 2 → 3 / 13 | 2 → 3 / 13 |
| 주축 전부가 보조축보다 높음 | 35 → 38 / 45 | 36 → 39 / 45 |
| 강축 집합과 주축 집합 일치 | 47 → 45 / 97 | 48 → 41 / 97 |

곡군 분리에서 03-01·03-15·19-13은 NOTES, 03-10·17-09는 CHORD, 25-12는 SCRATCH, 26-15는 JACK으로 고쳤다. 26-15의 전체 학습판은 NOTES다. 오판 7개는 03-02·05-04·07-01·09-07·23-13·23-15·25-08이다. 공동주축 누락은 07-07·09-07·13-01이다. 17-06은 강축 집합이 맞게 됐지만 03-12·19-08·23-03에는 각각 DELAY·JACK·NOTES가 더 붙었다. 별도 학습 예시 Akasagarbha는 NOTES 246.15, Satori는 NOTES 695.70과 SCRATCH 623.83이 상위 두 축이다.

| 같은 H 분할에서 바꾼 부분 | 1위 / 97 | 공동 모두 / 13 | 정확한 집합 / 97 | 중앙절대오차 | 100점 초과 / 177 |
| --- | ---: | ---: | ---: | ---: | ---: |
| H | 83 | 6 | 47 | 60.14 | 52 |
| 새 동작만 반영 | 90 | 5 | 50 | 69.85 | 59 |
| 상위 압력 그대로 외삽 | 90 | 10 | 45 | 56.76 | 48 |
| 동시부담 제외 | 89 | 10 | 45 | 56.57 | 48 |
| 박자 어긋남 별도 가산 | 90 | 9 | 45 | 56.76 | 48 |
| I | 90 | 10 | 45 | 56.63 | 48 |

[HARD 3~26 분포](results/hard-bands.tsv) · [고표본](results/high-support.tsv) · [26.xx 별도 외삽](results/upper26.tsv) · [기존 태그 대조](results/specialists.tsv)

기존 HARD 3.00~26.00 기준곡선과 8축 최고점을 비교한다. 관측 1천 명 이상에서 OJ5 최상단 근사군과 OJ6·7을 제외한다. 177개는 사용자 판정분 72개, 다른 곡군 눈금 개발분 84개, 보존분 21개다. 앞 두 집합은 각각 곡군 5분할, 보존분은 전체 학습 계수로 계산했다.

| 모집단 | 중앙절대오차 H → I | 100점 초과 H → I |
| --- | ---: | ---: |
| 위 177개 | 60.14 → 56.63 | 52 → 48 |
| 그중 눈금 개발분 84개 | 62.26 → 64.84 | 27 → 26 |
| 그중 보존분 21개 | 67.24 → 52.04 | 6 → 6 |
| 전체 학습 계수, 원본 시각 보유 186개 | 51.88 → 53.75 | 42 → 41 |
| 임시표 904개 | 27.13 → 27.13 | 48 → 48 |
| 전체 학습 계수, 합계 1,090개 | 30.28 → 30.86 | 90 → 89 |
| 26.xx 38개 중 1천 명 이상 11개 | 39.60 → 32.28 | 3 → 3 |

26.xx 첫 후보는 60.17점과 5개였다. 186개 중 16~20점대 과소는 10→11/56, 과대는 3→1/56이다. 4·6·24점대는 원본 시각 자료가 없다. 표에 있는 34·48·99개는 모두 임시 점수다.

## 재현

저장소 루트에서 [H의 복원 순서](../recovery_hand/README.md)에 따라 native-D와 native-H를 준비한다. Python 환경은 NumPy 2.3.5, SciPy 1.17.0, scikit-learn 1.8.0이며 C++17과 SQLite 개발 파일을 쓴다.

```sh
set -e
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
P=v53/concurrent
sha256sum -c v53/recovery_hand/SHA256SUMS.txt
sha256sum -c "$P"/SHA256SUMS.txt
python "$P"/contacts.py
python "$P"/calibrate.py
compile_i() { c++ -std=c++17 -O2 -Inative-D/LR2/chart_radar -Iv53/recovery_hand -Iv53/gesture -Iv53/independent "$P"/replay.cpp "$@"; }
compile_i -o measure-I
compile_i -DFITTED -o replay-I
python "$P"/evaluate_i.py ./measure-I ./replay-I
python "$P"/contrasts_i.py ./measure-I ./replay-I
python "$P"/trace_i.py
cp -R native-H native-I
python "$P"/install.py native-I
R=native-I/LR2/chart_radar
build_i() { c++ -std=c++17 -O2 -I"$R" "$@" -lsqlite3; }
build_i -DDIRECT_ONLY v53/independent/ablate.cpp -o direct-I
python "$P"/check_i.py ./direct-I
build_i "$P"/isolation.cpp -o isolation-I
./isolation-I
mkdir -p table-I
gzip -dc "$P"/results/charts-v53i.tsv.gz >table-I/charts-v53i.tsv
build_i "$P"/catalog_check.cpp -o catalog-I
./catalog-I table-I
for n in separation_check grip_check v47_runtime_check
do
    build_i "$R/tests/$n.cpp" -o "$n"
    "./$n" "$n-cache"
done
```

다음은 MD5가 확인된 249개 원본이 있을 때의 추가 검사다. 원본은 저장소에 배포하지 않는다.

```sh
./measure-I verified-bms/*.bms >direct-inputs-I.tsv
./replay-I verified-bms/*.bms >direct-scores-I.tsv
python "$P"/evaluate_i.py ./measure-I ./replay-I direct-scores-I.tsv direct-inputs-I.tsv
build_i v53/independent/ablate.cpp -o ablate-I
./ablate-I verified-bms/*.bms >pairs-I.tsv
build_i v52/replay_one.cpp -o game-I
python "$P"/check_i.py ./direct-I --pairs pairs-I.tsv --game ./game-I verified-bms
```

원본과 보존 순서 관측 오차 허용치 1e-7, C++·Python 표시점수 차이 0.00. [스크래치 제거 249쌍](results/scratch-pairs.tsv) 건반 변화 0, 단일 입력 증가 87,552번에서 타 축 변화와 해당 축 하락 0. [합성 20개](results/controls.tsv), [이어 붙이기 90쌍](results/phrases.tsv), [손동작 46개](results/hand-scores.tsv), [동시 동작 12개](results/concurrent-tests.tsv), 게임 검사 3종과 6,238행 내장표를 확인했다. 빈 캐시·확정표·오래된 임시표에서 각 249개를 재시작까지 검사했다. [캐시 이름](cache_i.py)은 헤더, 계수, 설치 코드에 따라 바뀐다.
