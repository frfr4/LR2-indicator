# v53H 연구 빌드 · 손가락 분리와 연타를 멈추는 시점

[사용자 판정 101개](../review/round1.txt)와 [G](../gesture/README.md)의 6,238개 실측을 이어 썼다. 249개에는 실제 입력 순서가 있다. 나머지 5,989개는 기존 값을 보존하며 게임이 원본을 읽을 때 교체한다. 이 폴더는 C++17 계산 코드와 검증 자료다. Windows 배포판은 C다.

## 13-10에서 서로 다른 두 부담을 찾았다

첫 건반을 0초로 놓고 [6곡의 건반 입력을 한 행씩 늘려](results/prefix.tsv.gz) 시작부터 해당 위치까지의 점수를 6,758번 다시 계산했다. 다음은 H 전체 학습 계수로 얻은 13-10 결과다. 변화량은 직전까지의 점수와 비교한 값이며 각 노트의 독립 난도나 실수 확률이 아니다.

| 시각 | 실제 건반 | 동작과 채점 |
| --- | --- | --- |
| 25.612~26.122초 | 67 → 2347 → 7 → 1357 → 27 → 3467 | 다른 손가락이 바뀌어도 7번은 6회 연속이다. JACK 35.83 → 249.07 |
| 45.510~45.646초 | 7 → 7 → 7 | 간격 약 68ms의 재타다. JACK 316.97 → 411.94 |
| 80.816~81.531초 | 1357 ↔ 246, 15행 53타 | 약 51ms마다 양쪽의 바깥과 안쪽이 교대한다. NOTES 424.31 → 478.75, JACK 461.70 → 461.72 |

세 번째 구간의 같은 건반은 102ms마다 돌아온다. 이 사실만 보고 JACK의 근거라고 예상했다가 실제 구간을 따로 재생해 해석을 고쳤다. [같은 시각과 행별 타수로 재배치](results/paired-runs.tsv)하면 다음과 같다. 각 손가락에 돌아오는 간격의 구성은 레인 대응을 제외하면 동일하다. 구간 전의 부하와 스크래치는 비웠다.

| 건반 두 모양 | NOTES | DELAY | JACK |
| --- | ---: | ---: | ---: |
| 1357 ↔ 246 원배열 | 203.61 | 119.18 | 0 |
| 1257 ↔ 346 | 186.51 | 89.30 | 0 |
| 1356 ↔ 247 | 196.05 | 109.34 | 0 |
| 1256 ↔ 347 | 178.09 | 78.48 | 0 |

40개 실제 채보에서 끊김 없이 두 모양이 4행 이상 번갈아 나오는 87구간을 찾았다. 양쪽을 모두 바꾼 경우보다 원배열의 NOTES가 87구간 모두 높았다. 차이의 중앙값은 11.50점이다. 이는 계산식의 반응 검사다. 87개의 플레이 실험으로 입증한 난도 차이는 아니다.

[249개 위치표](results/locations.tsv)의 시각 단위는 첫 건반부터 μs다. 1~3 또는 5~7만 투영해 4행의 최대 간격이 가장 작은 교대를 표시했다. 반대쪽과 중앙 건반이 섞일 수 있다. 239개에 한 번 이상 있었고, 세 간격이 모두 100ms 이내인 예는 117개였다. 이 경계는 집계에만 썼다. restart_us는 한 레인의 묶음 변화 신호가 가장 큰 재진입 시각이다. previous_counts는 그 전에 끝난 최대 7개 묶음이며, 교대 위치와 무관할 수 있다. 미발견 시각은 -1이다.

## 무엇을 손의 일로 보는가

- [Etterna 대응](../etterna/README.md)을 유지한다. NOTES는 Jumpstream·Handstream, DELAY는 Stream과 박을 쪼갠 흐름, JACK은 단독 재타와 JackSpeed, CHORD는 Chordjack이다. TECH와 SCRATCH를 따로 재며 어느 축도 주축 한 개에 맞춰 줄이지 않는다.
- [운지 계측](fingers.hpp)은 키보드의 약·중·검 / 엄·검·중·약, 비트콘 1048식의 엄·중·검 / 검·엄·중·약, 각 미러를 함께 사용한다. 1번을 항상 약지로 정하지 않는다. 이웃 손가락이 반대로 움직이는지, 둘 사이의 한 손가락만 교대하는지, 축 하나를 남기고 다른 손가락을 교체하는지, 한 손만 박자가 달라지는지 본다. 타격 순서로 추정하므로 실제 손가락·뗀 시각·누르는 힘은 미상이다.
- 각 레인에서 연타 간격과 한 묶음의 길이를 추적한다. 직전 두 묶음과 달라지는 정도, 한 번 건너뛴 뒤 재진입, 그립에서 같은 축을 계속 칠 때와 넓은 화음 전체를 바꾸는 경우를 구별한다. 규칙적 반복의 손 부담은 해당 동작에 남긴다. TECH는 그립·폭·박 조절과 멈춰야 할 타수의 변화에 반응한다.
- 건반은 스크래치를 뺀 시계, [스크래치](results/deck.tsv)는 원래 시계를 쓴다. 별도 타이밍, 건반 동시 그립 교체, 바깥쪽 건반으로의 복귀를 측정한다. 입력 간격마다 누적하고 회복시키며 짧은 피크와 장기·반복 부담을 남긴다. 곡을 몇 초 단위의 난도 유형으로 나누지 않는다.
- [학습](train_h.py)은 주축과 보조 관계, 강도가 다른 연습 패턴, 고표본 기준곡선을 사용한다. 후보끼리의 순위 비교는 학습에만 쓴다. [게임](rating.hpp)은 축마다 자기 관측만 읽고 음이 아닌 가중치와 공통 단조 눈금으로 점수를 만든다. 표시용 정규화나 다른 축 차감은 없다. STAMINA·SOF-LAN, EASY/HARD와 TOTAL의 실수 비용, 화면과 격자는 유지했다.

기전 가설은 [중지·약지의 동반 운동](https://pmc.ncbi.nlm.nih.gov/articles/PMC5167409/), [타건 순서와 속도](https://pubmed.ncbi.nlm.nih.gov/19201683/), [양손 박의 불일치](https://pubmed.ncbi.nlm.nih.gov/11963278/), [운동 순서의 묶음](https://pmc.ncbi.nlm.nih.gov/articles/PMC11671558/)을 참고했다. [1048식](https://note.com/allclearp_otoge/n/n017937bd606e)과 [키보드](https://detail.chiebukuro.yahoo.co.jp/qa/question_detail/q14229843984)는 가능한 배치 사례다. 회복 상수와 계수는 게임용 가설이며 연구에서 직접 얻은 인체 수치가 아니다.

## 같은 수를 다른 방식으로 치면

[46개 합성 패턴](results/hand-scores.tsv)에서 100ms 간격은 이름 끝의 12에 해당한다. 10과 18은 각각 약 83ms와 150ms다. 세 속도에서 아래 방향을 자동 검사한다.

| 고정 조건 | 바꾼 동작 | H 점수 |
| --- | --- | --- |
| 360타, 240행 | 13 ↔ 2 / 12 ↔ 3 / 13 ↔ 6 | NOTES 211.05 / 161.00 / 111.75 |
| 240타, 단타 교대 | 1 ↔ 2 / 1 ↔ 3 | DELAY 91.07 / 68.73 |
| 162타, 22.3초 | 3·2·3·2·3·2·3 / 1·1·2·3·3·3·5 / 3·1·2·3·5·1·3 | JACK 170.01 / 185.91 / 190.36 |
| 건반 241회, 스크래치 120회 | 건반과 동시 / 건반 사이 | SCRATCH 96.74 / 106.63, 건반 5축 불변 |

연타는 각 묶음 사이를 한 타씩 비우고 배열을 9회 반복했다. 뒤 두 조건은 길이별 개수까지 같다. [원시 관측](results/hand-tests.tsv)의 변화량과 최종 레이더 점수를 구별해야 한다. 스크래치의 방향은 이 예에서 관찰한 결과로, 모든 엇박이 더 어려워야 한다는 제약은 없다.

## 사용자 판정과 눈금

[판정표](results/judgments.tsv)에서 같은 곡군을 학습에서 전부 뺀 5분할을 비교한다. 강축은 검증 때만 6개 동작 최고점의 80% 이상으로 본다. 주축이 미확정인 13-06·17-11·23-10·25-07을 임의로 확정하지 않았다. 여러 후보를 비교한 개발 자료라 새 채보의 정확도로 일반화할 수 없다.

| 항목 | G 곡군 분리 | H 곡군 분리 | H 전체 학습 |
| --- | ---: | ---: | ---: |
| 1위가 지정 주축 중 하나 | 79/97 | 83/97 | 83/97 |
| 26점대 1위 | 10/13 | 12/13 | 12/13 |
| 전체 강축 집합 일치 | 44/97 | 47/97 | 48/97 |
| 공동주축 모두 강축 | 6/13 | 6/13 | 10/13 |
| 공동주축의 정확한 조합 | 3/13 | 2/13 | 2/13 |
| 모든 주축이 보조축보다 높음 | 36/45 | 35/45 | 36/45 |

- 곡군 분리에서 03-08·05-10·19-05·23-02·25-01·25-06·26-09·26-12를 새로 맞히고 03-01·03-10·03-15·23-15를 놓쳤다. 03-01과 03-15에서는 보조 SCRATCH가 1위다. 09-07은 NOTES가 1위이며 25-12는 JACK, 26-15는 NOTES를 과대평가한다. TECH 단독 주축 1개는 여전히 오판한다. G 전체 학습 주축은 85/97이었다.
- 17-14는 59.806~60.290초에 24 → 246 → 46 → 246 → 46이 나온다. 두 번째와 세 번째 사이가 약 194ms, 나머지는 약 97ms다. JACK은 332.55에서 431.21로 올라간다. 이 사례의 곡군 분리 JACK은 589.48, TECH는 408.66이다.
- Akasagarbha NOTES 242.74, Satori NOTES 695.04와 SCRATCH 667.39다. 두 곡은 사용자 예시로 학습에 넣었으며 일반화 검사에서 분리했다.

[입력별 재학습 대조](results/ablation.tsv)는 연습과 실제 채보에 같은 항목을 가린 뒤 각각 11회 재학습했다. G 입력 행도 H의 손실·연습·눈금을 쓴다. 상호작용이 있어 행간 차이를 더할 수 없다.

| H 학습에 사용한 관측 | 1위 /97 | 전체 강축 일치 /97 | 공동주축 모두 검출 /13 | 절대오차 중앙값 | 100점 초과 /177 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 전체 | 83 | 47 | 6 | 60.14 | 52 |
| 기존 G의 80열만 | 75 | 53 | 5 | 70.10 | 51 |
| 새 건반 관측 제외 | 73 | 53 | 5 | 68.21 | 54 |
| 새 스크래치 관측 제외 | 84 | 46 | 3 | 68.20 | 59 |
| 분리·반대방향·축 고정과 관련 항 제외 | 77 | 54 | 6 | 62.09 | 52 |
| 연타 묶음 변화와 비우기 제외 | 79 | 49 | 5 | 61.99 | 54 |

[고표본](results/high-support.tsv)은 보존된 HARD 3.00~26.00 기준곡선과 8축 최고점을 비교한다. 1천 명 이상이며 OJ5 최상단 근사군과 OJ6·7은 제외했다. [곡군 분리 177개](results/held-scale.tsv)는 판정분 72개, 사용자 판정이 없는 눈금 개발분 84개, 별도 보존분 21개다. 두 개발 집합은 각기 곡군으로 5분할해 재학습하고 보존분은 전체 학습 모델로 평가했다. 186개 중 이 조건에 들지 않는 9개는 제외했다.

| 모집단 | 절대오차 중앙값 G → H | 100점 초과 G → H |
| --- | ---: | ---: |
| 곡군 분리 177개 | 79.57 → 60.14 | 69 → 52 |
| 위 177개 중 보존 21개 | 79.34 → 67.24 | 9 → 6 |
| 학습 포함 입력 순서 보유 186개 | 68.26 → 51.88 | 60 → 42 |
| 임시표 904개 | 27.13 → 27.13 | 48 → 48 |
| 학습 포함 합계 1,090개 | 31.43 → 30.28 | 108 → 90 |

[3~26 전 구간](results/hard-bands.tsv)에서 4·6·24점대는 순서 자료가 없다. 186개 중 3~5점대 과대 이탈은 8→3/13, 21~23점대 과소 이탈은 11→8/30, 24~26.00 과소 이탈은 6→2/11이다. 16~20점대 과소 이탈은 9→10/56으로 늘었다. [26.xx의 38개](results/upper26.tsv)는 별도 외삽이다. 그중 1천 명 이상 11개의 중앙값은 60.17→39.60점, 100점 초과는 3→3개다. 선별 표본의 빈 구간과 오판을 남긴 연구판이다.

## 재현

저장소 루트에서 [F](../independent/README.md)와 [G](../gesture/README.md)의 복원 절차로 native-D와 native-G를 준비한다. 사용한 버전은 NumPy 2.3.5, SciPy 1.17.0, scikit-learn 1.8.0이다. C++17과 SQLite 개발 파일이 필요하다. 원본 파일 없이 보존한 시간 자료로 아래 검사가 가능하다.

```sh
set -e
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
P=v53/recovery_hand
sha256sum -c v53/gesture/SHA256SUMS.txt
sha256sum -c "$P"/SHA256SUMS.txt
python "$P"/baseline.py
compile_h() { c++ -std=c++17 -O2 -Inative-D/LR2/chart_radar -Iv53/gesture -Iv53/independent "$@"; }
compile_h "$P"/replay.cpp -o measure-H
python "$P"/train_h.py ./measure-H
compile_h -DFITTED "$P"/replay.cpp -o replay-H
python "$P"/evaluate_h.py ./measure-H ./replay-H
python "$P"/contrasts.py ./measure-H ./replay-H
python "$P"/ablation.py ./measure-H
compile_h "$P"/locate.cpp -o locate-H
python "$P"/locate.py ./locate-H ./measure-H
python "$P"/paired_runs.py ./replay-H
compile_h "$P"/prefix.cpp -o prefix-H
python "$P"/prefix.py ./prefix-H
cp -R native-G native-H
python "$P"/install.py native-H
H=native-H/LR2/chart_radar
c++ -O2 -std=c++17 -I"$H" -DDIRECT_ONLY v53/independent/ablate.cpp -o direct-H
python "$P"/check_h.py ./direct-H
c++ -O2 -std=c++17 -I"$H" "$P"/isolation.cpp -o isolation-H
./isolation-H
mkdir -p table-H
gzip -dc "$P"/results/charts-v53h.tsv.gz > table-H/charts-v53h.tsv
c++ -O2 -std=c++17 -I"$H" "$P"/catalog_check.cpp -lsqlite3 -o table-check-H
./table-check-H table-H
for n in separation_check grip_check v47_runtime_check
do
    c++ -O2 -std=c++17 -I"$H" "$H/tests/$n.cpp" -lsqlite3 -o "$n"
    "./$n" "$n-cache"
done
```

검증된 249개 MD5.bms 원본이 있는 경우 아래 직접 비교도 실행할 수 있다. 원본 BMS는 배포하지 않는다.

```sh
./measure-H verified-bms/*.bms > direct-inputs.tsv
python "$P"/timeline.py ./measure-H hand.npy direct-inputs.tsv
./replay-H verified-bms/*.bms > direct-scores.tsv
python "$P"/evaluate_h.py ./measure-H ./replay-H direct-scores.tsv
c++ -O2 -std=c++17 -I"$H" v53/independent/ablate.cpp -o ablate-H
./ablate-H verified-bms/*.bms > pairs-H.tsv
c++ -O2 -std=c++17 -I"$H" v52/replay_one.cpp -lsqlite3 -o game-H
python "$P"/check_h.py ./direct-H --pairs pairs-H.tsv --game ./game-H verified-bms
```

직접 입력과 시각 재생, Python과 C++의 표시점수 차이는 0.00이다. [스크래치 제거 249쌍](results/scratch-pairs.tsv)에서 건반 5축 변화 0, [합성 20개](results/controls.tsv), [이어 붙인 구간 90쌍](results/phrases.tsv), 단일 관측 증가 76,800회, 게임 회귀 3종, 6,238행 표 검사를 통과했다. 빈 캐시·확정표·잘못된 임시표에서 각각 249개를 읽고 재시작했다. [캐시 이름](cache_id.py)은 설치 코드와 헤더·계수에 따라 바뀐다.
