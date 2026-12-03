# v53N 선곡 레이더 시험판

[Windows x64 ZIP](../builds/OpenLR2_v53N_Windows_x64_candidate.zip) · [DX11 선곡 화면 10장](render/README.md) · [설치와 인수인계](인수인계.TXT) · [제보 10개](results/screens.tsv) · [1~28점대](results/levels.tsv) · [고표본 비교](results/comparison.tsv) · [개별 극단부](results/edges.tsv) · [변속](results/scroll.tsv) · [주축 변화](results/winners.tsv)

저레벨에서 잘 맞던 분류가 유지되는지, 극단적으로 빠른 동작의 차이가 레이더에 나타나는지 확인하는 시험판이다. 점수의 상하한을 없애면서 구간에 따라 오차가 커졌다. 스킨의 축·격자·좌표는 그대로이며 높은 수치는 격자 밖까지 나간다. 클리어 추정은 종전 계산식을 유지한다.

## 실제로 달라진 부분

- 재입력, 그립 전환, 시차, 분산 동시치기와 스크래치의 관측은 기존 마이크로초 단위 시계를 이용한다. [open_n.hpp](open_n.hpp)는 H 마지막 실측 구간의 기울기를 연장한다. I·L의 압력 제한과 J·L.2의 로그를 선곡에서 사용하지 않는다. 빠른 연속 단타와 한 손의 같은 손가락이 내는 부하는 일부 겹치므로 합성 크기를 쓴다. 동일한 흐름에서 얻은 건반 압력을 두 단계에서 따로 누적하지 않는다.
- 각 축에서 동작별 추정, 다른 손가락과 동시에 처리하는 부담, 빠른 반복의 세 추정 중 큰 값을 사용한다. 강도 추정은 정규화한 손동작과 압력의 기하평균을 1.65제곱한다. 짧은 반복은 0.38초, 지속은 2.8초, 누적은 17초의 회복 시간을 쓴다. TOTAL에 따른 위험은 같은 동작의 비용에 반영한다. 다른 축의 점수, 등급, 제목, MD5나 플레이 수를 재생 시 입력하지 않는다.
- 물리 단위는 K의 120개 관측을 바탕으로 새로 맞췄다. 468개 개발 차분과 기존 26점대 보조 11개만 눈금 목표를 제공한다. 1,878개 개발 차분의 속도 차이는 난이도 정답을 쓰지 않고 가속 역전에 벌점을 주는 데 썼다. 이 두 집단은 서로 겹친다. 학습 사례와 매우 다른 단일 동작에서는 잔차를 적용하지 않는다. 해당 동작량 자체는 계속 증가할 수 있다. 이 보정은 이웃한 동작 특성이 비슷하면 같은 환산 단위를 적용하는 실험이다.
- STAMINA는 짧은 시간과 긴 시간에 남은 체력 부채의 기하평균을 쓴다. 쉬는 구간이 길어지면 단기 부채가 더 빨리 줄어든다. SOF-LAN은 정지까지 고려한 실제 화면 이동으로 측정한다. 변속에 노출된 노트 부하와 변속 중 읽어야 하는 배치·타이밍 변화량의 기하평균에 70을 곱한다. 체력 배율 0.80, 기준 일량 0.93, 변속 배율 70은 이번 시험값이다. 두 축 모두 가장 높은 다른 축의 점수에 맞춰 줄이지 않는다. 다른 난이도에서 통하는 절대 단위인지는 추가 검증이 필요하다.
- 6,238개 전체의 순서와 램프 열이 같다. 2,835개는 원본과 대조해 저장한 시각으로 계산했다. 나머지 3,403개는 시각이 없어 M의 잠정행을 유지한다. 원본을 읽으면 N으로 다시 계산한다. 새 캐시에 구판의 7키 값이 들어가지 않는다.

## 결과 해석

리커맨드와 대조하는 값은 8축 중 최대다. 동작 주축은 NOTES, TECH, DELAY, JACK, CHORD, SCRATCH 중 최대다. 강축은 동작 최고점의 80% 이상으로 분류했다. [요약](results/summary.json)과 [구간표](results/levels.tsv)는 보존한 M과 N을 같은 시각에서 비교했다. 공개 Walkure HARD가 있는 차분은 1,236개다. 종전 눈금의 끝은 3.44와 25.44라 그 밖의 수치는 양쪽의 마지막 기울기로 연장한 비교값이다. 특히 1·2점대는 각각 2개·4개, 27 이상은 17개다. 리커맨드 한 등급이 요구하는 동작에 유일한 정답 점수가 있다는 뜻은 아니다.

| 대상 | 수 | M 중앙절대오차 | N 중앙절대오차 |
|---|---:|---:|---:|
| 1~5점대 | 110 | 31.76 | 27.64 |
| 6~14점대 | 431 | 39.16 | 39.10 |
| 15~23점대 | 459 | 32.85 | 29.74 |
| 24점대 | 99 | 28.28 | 29.15 |
| 25점대 | 82 | 14.92 | 38.52 |
| 26점대 | 38 | 26.88 | 62.66 |
| 27 이상 | 17 | 46.96 | 130.20 |

1~5점대는 동작 주축과 8축 1위가 각각 110개 모두 유지됐다. 1천 명 이상 주 비교군은 중앙절대오차가 34.687→32.505점이지만 100점 초과는 102→107개로 늘었다. 눈금 개발 468개를 뺀 622개의 중앙절대오차는 40.022→40.123점이다. 이미 여러 버전에서 확인한 곡이고 일부는 속도 대조에 쓰였다. 새로운 독립 평가로 해석하지 않는다. 사용자 주축 97/97과 공동주축 포함 12/13 유지, 강축 집합 일치 47→50/97이다. 별도 단독 전문표와 1위 일치는 297→290/363이다.

[OJ 분포](results/oj.tsv)는 버전별 주축을 표시한다. 대상이 달라지는 효과를 빼려면 archive_check.py로 M에서 DELAY가 1위인 차분을 고정한다. OJ 2~3의 28개는 중앙값 769.935→770.510, 5~6의 24개는 826.365→864.275다. 간격은 56.430→93.765점이다. 개별 순서나 등급 간 분리를 보장하지 않는다. FREEDOM DiVE와 Love & Justice의 NOTES 차이는 23.89→142.95점이다. 묵염 HYPER의 NOTES·TECH·DELAY는 2159.13·1253.35·2063.15까지 올랐고 JACK이 CHORD보다 커졌다. 변속 600 이상은 전체 표에서 8→14개, 800 이상은 0→2개다. 희소성만으로 정답 여부를 정하지 않는다.

[속도 검사](results/stress.json)와 [남은 역전](results/reversals.tsv)은 2,835개의 건반 5축에서 98%·원속·102%를 비교한다. 저장 시계에 롱노트 끝 시각이 없어 속도를 바꾼 SCRATCH는 판정에서 제외한다. 반전과 스크래치 제거 대조는 원속에서 했다. 6축이 반전에 불변이며 스크래치를 제거하면 건반 5축이 같고 SCRATCH는 0이다. 속도에 따른 건반 주축 변동은 147→119개, 최고점 하락은 4→3개다. 다음에는 banana man, Bouquet colore와 Melotte 333의 같은 시각 주변에서 단타 간격과 재입력 판정을 점검한다. OJ의 동작 주축과 체력 우세, 25점대 이상 과대치도 남아 있다.

## 재생 방법

저장소 루트에서 Python 3.11 이상으로 아래 두 검사를 실행한다. 원본 BMS와 추가 패키지는 필요 없다.

```sh
python v53/open/probe.py
python v53/open/archive_check.py
```

전체 재생은 NumPy, SciPy, pandas, scikit-learn과 C++17 및 SQLite 개발 파일을 사용한다. [Windows 빌드](../../.github/workflows/OpenLR2-radar-v53n.yml)의 순서대로 M을 설치한 뒤 M의 LR2/chart_radar 폴더를 따로 보존하고 open/install.py를 적용한다. OPENLR2는 이 N 설치 루트, M_HEADERS는 보존한 M 헤더 경로다. 표와 관측을 다시 생성하는 명령은 작업 폴더에서 실행한다. SQLite 헤더가 기본 경로에 없으면 컴파일러에 경로를 추가한다.

```sh
set -e
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
N=v53/open
H="$OPENLR2/LR2/chart_radar"
build() { c++ -std=c++17 -O2 -I"$H" "$@" -lsqlite3; }
for f in replay_n profile base stress_n price validate_n catalog_check isolation; do
    build "$N/$f.cpp" -o "$f"
done
python "$N/replay_n.py" ./replay_n replay.npz
python "$N/profile_n.py" replay.npz ./profile profile.npz
python "$N/prepare_n.py" replay.npz profile.npz input enriched
./base < input > base.txt
python "$N/stress_n.py" ./stress_n stress.npz
python "$N/calibrate_n.py" profile.npz base.txt stress.npz
./price < enriched > out
python "$N/report_n.py" replay.npz out
python "$N/validate_n.py" ./validate_n valid.npz stress.npz
build v53/independent/ablate.cpp -DDIRECT_ONLY -o direct
python "$N/check_n.py" ./direct
mkdir -p native
gzip -dc "$N/results/charts-v53n.tsv.gz" > native/charts-v53n.tsv
./catalog_check native
./isolation
build v52/replay_one.cpp -o replay_game
c++ -std=c++17 -O2 -I"$M_HEADERS" v52/replay_one.cpp -lsqlite3 -o replay_old
python "$N/check_game.py" ./replay_game ./replay_old
python "$N/archive_check.py"
```

check_game.py는 v44 묶음에 있는 축약 차분 6개로 빈 캐시·확정 표·기존 잠정행과 재시작을 검사한다. 각 파일명은 원곡의 식별자이며 축약 파일 자체의 해시는 아니다. 보존된 2,835개의 입력은 전체 게임 설치본으로 원본 파일을 다시 불러온 시험과 구별한다. 배포 후에는 WORKLOG.md의 마지막 기록과 [빌드 인수인계](../builds/인수인계.TXT)를 이어서 본다.

## 다음 작업에서 확인할 과대치

[같은 차분으로 고정한 DELAY 비교](results/delay-fixed.tsv)와 [동작별 계산 내역](results/paths.tsv)을 같이 본다. 공개 HARD 25 이상에서 8축 중 SCRATCH가 가장 큰 16개 중 9개가 기준 눈금과 100점 넘게 다르다. 두 DISCHARGE RUSH의 SCRATCH는 1555.65와 1499.26이다. 첫 차분은 강도 1555.65와 동작 추정 1548.24가 가깝고, 다른 차분은 동작 추정 1499.26이 강도 1314.11보다 크다. 한 쪽만 수정해도 다른 경로에 높은 값이 남는다. 키보드와 턴테이블을 따로 분석해 손목·건반 병행을 어느 관측에서 중복으로 세는지 확인해야 한다. 공개 HARD는 축별 점수의 정답이 아니므로 이 수치만으로 개별 축을 줄이지 않는다.

paths.tsv의 세 값에는 이미 같은 물리 단위를 적용했다. 다음 명령으로 원래 관측에서 동작 축 17,010개의 최종값과 세 추정 중 최댓값의 일치를 확인하고 표를 다시 쓴다.

```sh
build "$N/explain_n.cpp" -o explain
./explain < enriched > paths
python "$N/outliers.py" replay.npz paths
```
