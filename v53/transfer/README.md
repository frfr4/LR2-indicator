# v53J 연구 빌드 · 손가락 복귀와 화음 구분

[I의 검증 자료](../concurrent/README.md)와 [사용자 판정 101개](../review/round1.txt)를 이어 썼다. 6,238차분 중 실제 순서가 있는 249개에 손동작 계산을 적용했다. 임시표 5,989개 중 34개에는 TOTAL에 따른 위험만 반영했고, 5,955개 행은 I와 동일하다. 게임이 원본을 읽을 때 임시행을 실제 순서로 다시 계산한다. Windows 배포판은 C를 유지한다.

[판정별 비교](results/judgments.tsv) · [1·2위 차이와 미지정 강축](results/margins.tsv) · [고표본 이탈 원인](results/errors.tsv) · [전체 결과](results/summary.json) · [안정성](results/diagnostics.json)

## 판정과 오차

주축이 확정된 97개에서 지정 주축 중 하나가 1위이면 적중으로 센다. 13-06·17-11·23-10·25-07은 주축을 확정하지 않았다. 강축 기준은 6개 동작 축 최고점의 80%다. 강축이 주축 집합과 정확히 일치하는지, 사용자가 말한 보조축까지 허용하면 맞는지도 따로 센다. 이 기준은 검사용이다.

| 지표 | 곡군 분리 I → J | 전체 학습 I → J |
| --- | ---: | ---: |
| 주축 1위 | 90 → 95 / 97 | 87 → 92 / 97 |
| 26점대 주축 1위 | 13 → 13 / 13 | 12 → 12 / 13 |
| 모든 공동주축이 강축 | 10 → 12 / 13 | 10 → 12 / 13 |
| 공동주축과 강축이 정확히 일치 | 3 → 3 / 13 | 3 → 3 / 13 |
| 전체 주축과 강축이 정확히 일치 | 45 → 45 / 97 | 41 → 41 / 97 |
| 보조축까지 허용하고 주축 누락·미지정 강축 없음 | 54 → 56 / 97 | 52 → 53 / 97 |
| 모든 주축이 모든 보조축보다 높음 | 38 → 41 / 45 | 39 → 42 / 45 |

곡군을 분리해 H를 다시 학습한 뒤 I 점수가 저장값과 일치하는지 확인한다. 같은 계수로 J 동작을 평가한다. **사용자 판정과 오차를 후보 선정에도 여러 차례 참고했다.** 곡군을 제외한 재학습만으로 새 채보에 대한 정확도를 확정할 수 없다. 1·2위가 10점 이내인 판정은 10개다. 19-05의 NOTES와 CHORD는 0.17점 차이다.

* 03-02는 DELAY에서 NOTES, 09-07은 NOTES에서 SCRATCH로 바뀌었다. 09-07은 중간에 다른 키가 들어가도 이어지는 JACK도 강축이다. 23-13과 23-15는 JACK에서 CHORD, 25-08은 CHORD에서 NOTES로 바뀌었다. 07-07도 JACK을 공동주축으로 포착했다.
* 05-04는 사용자가 TECH 주축과 SCRATCH 보조로 봤다. 분리 평가에서 SCRATCH 291.13과 JACK 249.03이 TECH 163.59보다 높다. 07-01은 NOTES 265.81과 JACK 277.16이 모두 강축이지만 CHORD 327.67이 앞선다.
* 13-01은 NOTES·DELAY·CHORD 중 DELAY만 강축이다. 564.04 / 737.43 / 240.67로 벌어지고 HARD 환산 기준 453.05보다 최고점이 284.38점 높다. 1위 적중만 보면 이 실패를 놓친다.
* 전체 학습판에서는 19-05·23-02·26-15도 1위가 틀린다. 이전 별도 예시 Akasagarbha는 NOTES 232.65가 1위다. Satori는 NOTES 729.70, SCRATCH 662.12가 상위 두 축이다. 두 예시는 학습에 사용했다.

[HARD별 3~26 분포](results/hard-bands.tsv) · [곡군 분리 등급별 오차](results/held-bands.tsv) · [고표본 1,090개](results/high-support.tsv) · [26점대 외삽](results/upper26.tsv)

기존 HARD 3.00~26.00 환산 기준과 8축 최고점을 비교한다. 100점은 레이더 점수 단위다. 관측 1천 명 이상에서 OJ5 최상단 근사군과 OJ6·7을 제외한다. 판정분과 눈금 개발분은 각각 곡군 5분할로 계산하고 보존분은 전체 학습 계수를 썼다. 보존분 21개는 최종 계수 선택의 목적식에서 뺐지만 이전 진단에서 봤다.

| 모집단 | 중앙절대오차 I → J | 100점 초과 I → J |
| --- | ---: | ---: |
| 곡군 분리 177개 | 56.63 → 55.49 | 48 → 37 |
| 그중 판정분 72개 | 56.60 → 54.14 | 16 → 14 |
| 그중 눈금 개발분 84개 | 64.84 → 55.95 | 26 → 19 |
| 그중 보존분 21개 | 52.04 → 45.39 | 6 → 4 |
| 전체 학습판 실제 순서 186개 | 53.75 → 51.83 | 41 → 34 |
| 임시표 904개 | 27.13 → 27.13 | 48 → 45 |
| 전체 학습판 합계 1,090개 | 30.86 → 30.50 | 89 → 79 |
| 26점대 외삽 11개 | 32.28 → 15.83 | 3 → 3 |

177개의 절대오차는 95개 감소, 82개 증가다. 90백분위는 150.22→130.05다. 13개가 100점 이내로 돌아왔고 13-10과 The Lady Is A Trump가 새로 초과했다. 5·7점대 18개에서 과대 7개, 21·22점대 16개에서 과소 7개다. 4·6·24점대 34·48·99개는 전부 임시표다. 26점대 38개 중 실측 순서는 13개, 관측 1천 명 이상 11개 중 실제 순서는 5개다. 26.xx는 기존 기준을 밖으로 연장한 별도 지표다.

## 무엇을 측정했나

[Etterna와 축 정의](../etterna/README.md) · [시각과 손동작](exchange.hpp) · [연타 묶음](repeat.hpp) · [독립 채점](points_j.hpp) · [249개 관측](results/signals.tsv)

* **NOTES**는 Jumpstream·Handstream이다. 공유 건반 없이 손 모양이 바뀔 때 최근 16번의 모양과 간격을 비교한다. 익숙한 반복과 새로운 배치 양쪽을 처리하는 흐름을 센다.
* **DELAY**는 잘게 쪼갠 Stream이다. 서로 다른 건반이 거의 동시에 쳐지는 일이 반복되면 한 번에 준비하는 동작의 폭을 늘린다. 첫 타부터 재고, 이미 포함한 건반은 다시 합치지 않는다. 앞 타격과 가까운 한 번의 롤은 결합 근거가 약하다. 원래 시각은 건반별 복귀와 턴테이블 측정에 남긴다.
* **JACK**은 Chordjack 이외의 Jack·Jackspeed다. 한 행을 건너 같은 건반으로 돌아오는 시점과 주기를 본다. **TECH**에는 같은 손가락이 몇 번에서 멈추고 다시 들어가야 하는지의 변화와 비워 둔 박을 반영한다. 중간에 다른 타격이 끼면 124~196ms 사이 25개 복귀 가정을 중앙에 더 큰 가중치를 두고 평균한다. 이 값은 모델 가정이며 사용자별 실측 분포는 없다.
* **CHORD**는 Chordjack이다. 화음에서 한 손가락이 계속 남는 동작, 남는 손가락이 바뀌는 동작, 같은 손의 두 손가락 이상이 재타할 때 새로 합류한 손가락을 구별한다. 반복 횟수가 많아도 속도가 느리면 같은 축의 동작 강도가 낮게 반영된다.
* **SCRATCH**는 직전과 직후 같은 키에 손이 필요한지, 바깥쪽 키까지 손을 뻗는 정도, 스크래치 간격과 손 모양의 동시 변화, 건반 재타와 3대2에 가까운 박 차이를 본다. 키보드와 비트콘, 스크래치 좌우와 중앙 키 배정은 미상이다. 양쪽 손에 바깥 세 키 또는 네 키를 가정한다. 실제 손가락과 손목 움직임을 직접 관측한 자료는 없다.

각 축은 자기 동작과 공통 물리량으로 계산한다. 추론 과정에서 다른 축 점수, 1위, MD5, 곡명, HARD를 참조하지 않는다. 기존 4초·12초 건반 압력의 위치 변화와 같은 손가락 재사용 강도를 단위 교정에 썼다. 구간 길이로 패턴 이름을 정하지 않는다. 750점 이후에도 로그 곡선으로 계속 증가한다. STAMINA·SOF-LAN, 원래 TOTAL과 POOR 피해, 램프 및 UI는 유지했다.

## 실수 비용과 검증 한계

[TOTAL 39개](results/risk.tsv) · [같은 플레이어가 양쪽을 친 다섯 쌍](results/paired-risk.tsv) · [계수 산출](scale_j.py)

헤더 TOTAL에 의한 HARD 추가 피해만 공통 배율로 반영했다. 스크래치 제거로 노트 수가 달라져도 건반 점수가 달라지지 않게 했다. 원본과 같은 곡군을 뺀 개발분 632개 중 배율이 1을 넘는 8개에서 로그 잔차를 회귀하고 표본 수가 작아 기울기를 절반으로 줄였다. TOTAL 240 이상 또는 헤더가 없으면 가산하지 않는다. 39개 중 실제 순서는 5개다.

고표본 중 계수 산출에 쓰지 않은 8개의 J 중앙절대오차는 배율 적용 전 42.50, 후 34.02다. 100점 초과는 1개로 같다. 별도 [기존 플레이어 대조](../risk/results/matched-players.tsv.gz)에서 양쪽 모두 1천 명 이상이고 비용비 조건 1.5인 HARD 다섯 쌍의 공통 플레이어 수 합계는 29,240이다. 비용이 큰 쪽만 달성한 경우 223건, 반대쪽만 달성한 경우 9,277건이다. 쌍 사이에 플레이어가 중복될 수 있다. 실제 배치와 난도 차이도 있어 TOTAL 단독 효과로 해석할 수 없다.

## 안정성 및 게임 검사

[원본별 속도 검사](results/speed-tests.tsv) · [스크래치 제거 대조](results/scratch-pairs.tsv) · [동일 타수 비교](results/transfer-tests.tsv)

249개의 좌우를 반전해도 6축 점수는 전부 같다. 건반·스크래치·홀드의 시각을 함께 바꾼 0.98배와 1.02배에서 원속의 주축과 달라진 곡은 각각 8개와 4개다. 빠른 쪽의 6축 최고점이 느린 쪽보다 낮은 경우는 없었다. 각 축이 항상 같은 비율로 움직인다는 뜻은 아니다.

* 26-10은 한 번의 롤 안에 여러 번 끼어든 작은 시간차 때문에 초기 후보에서 2%만 빨라져도 CHORD가 245.01점 올랐다. 앞 동작부터 다시 준비할 수 있는 정도를 반영한 이후 190.78 → 197.07 → 203.25다.
* 23-07의 TECH는 손가락 복귀 가정 하나만 쓰면 원속 대비 최대 166.67점 변했다. 마지막 후보의 최대 변화는 63.11점이다. 전체 학습판 186개에서 100점 초과는 이 조정 직전 33개에서 34개가 됐다.
* 한 화음을 잡은 채 일부 손가락을 바꾸는 240행은 83.3·100·150ms 간격에서 CHORD 231.57·184.88·109.92다. 이전 실험은 711.62·711.09·710.34로 속도 차이를 놓쳤다.
* [기존 손동작](results/hand-scores.tsv)과 [동시 동작](results/concurrent-tests.tsv)도 비교했다. 13-2 교대와 인접 교대, 같은 손과 반대 손, 3·1·2·3·5·1·3 연타와 같은 타수의 정렬된 진행을 대조한다. 게임에서 스크래치를 제거한 249쌍의 건반 5축 차이는 모두 0이다. 89,472번의 단일 관측 증가에서 해당 축이 감소하거나 다른 축이 바뀐 경우도 없다.

## 재현

저장소 루트에서 실행한다. 원본이 없어도 먼저 Python 표준 라이브러리로 보존 상태를 확인할 수 있다.

```sh
set -e
P=v53/transfer
sha256sum -c "$P"/SHA256SUMS.txt
sha256sum -c v53/concurrent/SHA256SUMS.txt
python "$P"/archive_check.py
```

[I의 복원 절차](../concurrent/README.md)에 따라 native-D, native-I와 measure-I를 준비한다. NumPy 2.3.5, SciPy 1.17.0, scikit-learn 1.8.0 및 C++17과 SQLite 개발 파일을 사용했다. 교차검증용 연습 채보에는 기존 I 측정기를 사용한다.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python "$P"/audit_j.py
python "$P"/scale_j.py
compile_j() { c++ -std=c++17 -O2 -Inative-D/LR2/chart_radar -Iv53/concurrent -Iv53/recovery_hand -Iv53/gesture -Iv53/independent "$P"/replay.cpp "$@"; }
compile_j -o measure-J
compile_j -DFITTED -o replay-J
python "$P"/evaluate_j.py ./measure-J ./replay-J ./measure-I
python "$P"/contrasts_j.py ./measure-J ./replay-J
python "$P"/stability.py
```

원래 입력은 `--original-clock`, 근접 타건만 반영한 입력은 `--prepared-only`로 재생한다. 각 동작의 효과를 하나씩 뺀 결과는 [오차표](results/errors.tsv)와 [요약의 ablation 항목](results/summary.json)에 있다. J_without_both는 근접 타건과 복귀 인식 범위를 둘 다 뺀 값이고 J_without_smoothing은 복귀 인식 범위만 뺀 값이다. 원본이 없을 때 stability.py는 저장한 원속 점수만 다시 대조한다.

```sh
cp -R native-I native-J
python "$P"/install.py native-J
R=native-J/LR2/chart_radar
build_j() { c++ -std=c++17 -O2 -I"$R" "$@" -lsqlite3; }
build_j -DDIRECT_ONLY v53/independent/ablate.cpp -o direct-J
python "$P"/check_j.py ./direct-J
for n in isolation clock_check catalog_check
do
    build_j "$P/$n.cpp" -o "$n-J"
done
./isolation-J
./clock_check-J
mkdir -p table-J
gzip -dc "$P"/results/charts-v53j.tsv.gz >table-J/charts-v53j.tsv
./catalog_check-J table-J
for n in separation_check grip_check v47_runtime_check
do
    build_j "$R/tests/$n.cpp" -o "$n-J"
    "./$n-J" "$n-J-cache"
done
```

다음은 파일명이 MD5인 원본 249개가 있을 때만 수행한다. 원본 BMS는 배포하지 않는다.

```sh
./measure-J verified-bms/*.bms >direct-inputs-J.tsv
./replay-J verified-bms/*.bms >direct-scores-J.tsv
python "$P"/evaluate_j.py ./measure-J ./replay-J ./measure-I direct-scores-J.tsv direct-inputs-J.tsv
build_j "$P"/sensitivity.cpp -o sensitivity-J
./sensitivity-J verified-bms/*.bms >speed-J.tsv
python "$P"/stability.py speed-J.tsv
build_j v53/independent/ablate.cpp -o ablate-J
./ablate-J verified-bms/*.bms >pairs-J.tsv
build_j v52/replay_one.cpp -o game-J
python "$P"/check_j.py ./direct-J --pairs pairs-J.tsv --game ./game-J verified-bms
python "$P"/archive_check.py
```

원본과 보존 시각의 관측 입력 허용 오차는 1e-7이다. C++과 Python의 최종 표시점수 차이는 0.00이다. 빈 캐시, 확정표, 오래된 임시표 세 조건에서 원본 249개씩 재시작까지 검사했다. 7키 SQLite 캐시는 헤더와 설치 코드가 달라질 때마다 [cache_j.py](cache_j.py)가 다시 구분한다.
