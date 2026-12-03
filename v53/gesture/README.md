# v53G 연구판 — 같은 손가락이 남는 연타와 화음 이동

[사용자 판정 101개](../review/round1.txt)와 6,238차분의 실측을 보존하고 [F](../independent/README.md)에서 이어 작업했다. 실제 입력 순서가 있는 249개와 건반 실측 분포만 있는 5,989개를 구분했다. Windows 배포판은 C를 유지한다.

## 어느 판정이 바뀌었나

[판정표](results/judgments.tsv)의 G_group_cv는 같은 곡군을 학습에서 전부 제외한 예측이다. 13-06·17-11·23-10·25-07은 주축을 임의로 정하지 않았다. 공동주축은 13개, 주축과 보조축이 모두 있는 사례는 45개다.

| 지표 | F 곡군 분리 | G 곡군 분리 | G 전체 학습 |
| --- | ---: | ---: | ---: |
| 1위가 지정한 주축 중 하나 | 74/97 | **79/97** | 85/97 |
| 공동주축을 강축으로 모두 검출 | 5/13 | **6/13** | 9/13 |
| 공동주축과 강축의 정확한 일치 | 3/13 | 3/13 | 3/13 |
| 단일 포함 전체 강축 집합 일치 | 47/97 | 44/97 | 49/97 |
| 주축이 모든 보조축보다 높음 | 35/45 | 36/45 | 37/45 |
| 26점대 주축 1위 | 10/13 | 10/13 | 12/13 |

6개 동작 축 최고점의 80% 이상을 검증용 강축으로 정의했다. 표시 점수에는 이 경계를 쓰지 않는다. 같은 분할에서 순서를 가리면 1위가 77→76/97이다. 여러 후보를 비교하며 개발한 데이터이고 사람이 아는 곡 위주로 고른 표본이므로 독립적인 전체 모집단 정확도로 해석하지 않는다.

| 사례 | 사용자 주축 | F → G 곡군 분리 1위 | 해석 |
| --- | --- | --- | --- |
| 03-07 | DELAY | NOTES → DELAY | 잘게 나눠 이어지는 이동 |
| 05-13 | JACK | TECH → JACK | 불규칙해도 유지되는 재타 |
| 07-08 | JACK | CHORD → JACK | JACK 530.60, CHORD 354.64 |
| 11-05 | DELAY+JACK | NOTES → JACK | DELAY 205.53은 JACK 295.57의 80% 미만 |
| 21-12 | CHORD | DELAY → CHORD | CHORD 670.89가 1위지만 다른 강축도 세 개 |
| 26-11 | DELAY | NOTES → DELAY | 분할 흐름이 주축으로 이동 |
| 26-15 | DELAY+JACK | JACK → NOTES | 두 동작 모두 강축이지만 1위는 오판 |

09-07은 여전히 NOTES가 1위다. 23-02는 전체 학습에서 JACK을 찾았고 곡군을 빼면 CHORD가 앞선다. 사용자 주축의 강축 검출은 JACK 13→16/18, CHORD 17→16/18, SCRATCH 9→8/12다. TECH 단독 주축은 한 사례뿐이며 맞히지 못했다.

## 사람 손의 움직임과 계산

- [연속성 진단](results/continuity.tsv)에서 07-08은 같은 건반이 최장 30회 이어지고 19-08은 5회다. 연속 화음에서 공유 손가락이 바뀐 행은 각각 0.39%, 21.04%다. 진단표의 200·145·75ms는 집계를 위한 경계이며 점수를 나누는 기준으로 사용하지 않는다.
- [gesture.hpp](gesture.hpp)는 F의 40개 관측을 유지한다. NOTES는 화음이 겹치지 않으면서 폭과 위치가 바뀌는 Jumpstream·Handstream, DELAY는 Stream과 연속 분할 타격, JACK은 Jackspeed와 일정한 간격으로 같은 손가락이 돌아오는 동작을 추가 계측한다. 단일 연타와 그립의 폭이 바뀌는 연타를 구분한다. 동일 화음의 재타는 CHORD로 측정한다. CHORD·TECH·SCRATCH에는 새 관측을 추가하지 않았다. [Etterna를 참고한 대응](../etterna/README.md)을 유지했다.
- 각 타격에서 짧은 회복·중간 회복·긴 회복, 누적 동작량, 그 순간의 병행 압력을 따로 측정한다. [학습](learn.py)에서 순간 최고점에 과적합하지 않도록 다섯 관측의 정규화 강도를 다르게 둔다. 공식 HARD 기준값이 없을 때는 이전 실측 눈금을 약한 근거로 쓰며 절대점수 오차의 가중치만 40%로 둔다. 사람의 순위 판정은 같은 비중을 유지한다.
- [실시간 채점](points.hpp)은 축별로 자기 관측만 읽는다. 계수는 0 이상이며 각 항은 단조 증가하거나 일정하다. 학습할 때만 순위와 기준군 최고점을 비교한다. 고정된 8개 경험 기준점의 아래는 1.18승, 위는 상한 없는 로그 연장이다. 한 축의 표시값을 다른 축의 점수로 나누거나 빼는 경로가 없다.
- [임시표 교정](pressure_scale.py)은 F의 잠정 건반 점수를 사용한다. 스크래치를 제거한 채 측정한 길이·타수·밀도 5열과 건반 압력 분위수 120열로 개발 곡군의 로그 눈금 오차를 학습한다. 적용 때 오직 이 물리량으로 양의 환산 단위를 구한다. 5,989개에서 건반 다섯 축의 1위가 바뀐 경우는 0개다. SCRATCH는 모든 행에서 원본과 같은 18개 관측을 쓴다. 원본을 읽으면 임시 건반 점수를 교체한다.
- STAMINA·SOF-LAN, 두 램프와 TOTAL 실수 비용, 스킨과 격자는 그대로다. ★1 Akasagarbha는 NOTES 275.27, ★19 Satori는 NOTES 567.52와 SCRATCH 521.84다. 둘은 별도 훈련 예시다.

## 리커맨드 3~26과 절대 눈금

[고표본 원자료](results/high-support.tsv)는 기존 3.00~26.00 기준에서 관측 인원 1천 명 이상 1,090개다. OJ5 최상단 근사군과 OJ6·7은 제외했다. 오차는 8축 최고점과 해당 지력의 보존 기준곡선 간 거리다. 아래 행은 서로 겹친다.

| 대상 | 절대오차 중앙값 F → G | 100점 초과 건수 F → G |
| --- | ---: | ---: |
| 전체 1,090개 | 48.29 → 31.43 | 193 → 108 |
| 순서 있는 186개 | 71.13 → 68.26 | 58 → 60 |
| 임시표 904개 | 45.25 → 27.13 | 135 → 48 |
| 다른 곡군 중 reserved 197개 | 48.48 → 35.18 | 30 → 19 |
| 임시표 개발용 670개를 다시 5분할 | 44.27 → 32.81 | 110 → 64 |

개발용 670개는 F의 임시표 식과 G의 추가 교정을 둘 다 폴드마다 재학습했다. 1,090개 전수 집계에는 학습 자료가 포함된다. 총 감소분은 임시표 개선에 기인한다. 원본에서 큰 이탈을 줄이는 과제가 남았다.

[24개 구간](results/hard-bands.tsv)의 하단과 상단을 같이 확인한다. G 중앙값은 3점대 201.30, 5점대 227.06, 15점대 478.45, 23점대 694.92, 24점대 741.60, 26점대 784.14다. 3~5점대는 여전히 높다. [26.xx 38개](results/upper26.tsv)는 보존 곡선 마지막 구간의 기울기를 연장해 별도로 검사했다. 그중 1천 명 이상 11개에서 100점 초과 4→3건, 중앙값 85.80→60.17이다. 상단의 외삽이며 학습 또는 기존 1,090개에 넣지 않았다.

## 재현과 회귀 검사

저장소 루트에서 [F의 복원 절차](../independent/README.md)에 따라 native-D와 native-F를 만든다. 기존 F 헤더와 표를 그대로 보존한다. Python 의존성은 NumPy 2.3.5, SciPy 1.17.0, scikit-learn 1.8.0, 네이티브는 C++17과 SQLite 개발 파일이다.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
P=v53/gesture
sha256sum -c "$P"/SHA256SUMS.txt
python "$P"/inspect_motion.py
c++ -std=c++17 -O2 -Inative-D/LR2/chart_radar -Iv53/independent "$P"/replay.cpp -o measure-G
python "$P"/learn.py ./measure-G
c++ -std=c++17 -O2 -DFITTED -Inative-D/LR2/chart_radar -Iv53/independent "$P"/replay.cpp -o replay-G
python "$P"/evaluate_g.py ./measure-G ./replay-G
cp -R native-F native-G
python "$P"/install.py native-G
H=native-G/LR2/chart_radar
c++ -O2 -std=c++17 -I"$H" -DDIRECT_ONLY v53/independent/ablate.cpp -o direct-G
python "$P"/check_g.py ./direct-G
c++ -O2 -std=c++17 -I"$H" "$P"/isolation.cpp -o isolation-G
./isolation-G
mkdir -p table-G
gzip -dc "$P"/results/charts-v53g.tsv.gz >table-G/charts-v53g.tsv
c++ -O2 -std=c++17 -I"$H" "$P"/catalog_check.cpp -lsqlite3 -o table-check-G
./table-check-G table-G
for n in separation_check grip_check v47_runtime_check
do
    c++ -O2 -std=c++17 -I"$H" "$H/tests/$n.cpp" -lsqlite3 -o "$n"
    "./$n" "$n-cache"
done
```

MD5.bms로 검증된 원본 249개가 추가로 있으면 직접 검사한다. 기존 사건 시각과 ±1μs 보정은 저장소에 있다. 원본 BMS는 재배포하지 않는다.

```sh
./replay-G verified-bms/*.bms >direct-scores.tsv
python "$P"/evaluate_g.py ./measure-G ./replay-G direct-scores.tsv
c++ -O2 -std=c++17 -I"$H" v53/independent/ablate.cpp -o ablate-G
./ablate-G verified-bms/*.bms >pairs-G.tsv
c++ -O2 -std=c++17 -I"$H" v52/replay_one.cpp -lsqlite3 -o game-G
python "$P"/check_g.py ./direct-G --pairs pairs-G.tsv --game ./game-G verified-bms
```

[원본 249쌍](results/scratch-pairs.tsv)에서 스크래치 유무에 따른 건반 5축 차이는 0.00이다. 관측 단독 증가 30,720회, [합성 20개](results/controls.tsv), [구간 연결 90쌍](results/phrases.tsv), 내장표 6,238행과 원본 249개를 빈 캐시·확정표·잘못된 임시표 및 재시작으로 확인했다. 채점 헤더·계수·패치 내용이 바뀌면 [캐시 이름](cache_id.py)이 달라진다. 같은 시험 폴더에서 이전 점수의 재사용을 막고 재시작한 뒤에는 새 점수를 읽는지 검증했다.
