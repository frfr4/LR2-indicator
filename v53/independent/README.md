# v53F 연구판 — 동작별 독립 점수

기존 6,238차분의 실측을 재사용했다. [E](../attribution/README.md)의 CHORD에 의한 JACK 감쇠와 여섯 축을 최고점에 맞추는 배율을 게임 계산 경로에서 제거했다. 각 동작의 관측치가 같으면 다른 축이 아무리 높아도 그 동작의 점수는 같다. 분류 정확도와 절대 눈금에 해결할 문제가 남아 Windows 배포판은 C를 유지한다.

## 실제로 달라진 점

| 대조 | E | F |
| --- | ---: | ---: |
| 원본에서 스크래치만 뺐을 때 건반 5축 중 하나라도 달라진 차분 | 246/249 | 0/249 |
| 스크래치가 있을 때 한 건반 축이라도 낮아진 차분 | 148/249 | 0/249 |
| 같은 점프스트림에 스크래치 추가 시 NOTES | 196.59 → 293.98 | 223.21 → 223.21 |
| 위 예시에서 F의 SCRATCH | — | 0 → 225.20 |
| 핸드스트림 뒤에 연타 추가 시 F의 NOTES | — | 263.04 → 263.04 |
| 같은 예시에서 F의 JACK | — | 153.03 → 291.02 |

[원본 249쌍](results/scratch-pairs.tsv)은 같은 BMS와 같은 난수 시드로 비교했다. 열 값은 원본에서 턴테이블을 제거한 버전을 뺀 점수다. 차이에는 E의 정규화와 장비 상호작용이 함께 반영된다. [합성 대조 20개](results/controls.tsv)와 [순서를 바꿔 이은 90쌍](results/phrases.tsv)도 따로 검사했다. 뒤에 다른 동작을 붙였을 때 앞 동작 점수는 66쌍이 유지되고 24쌍이 올랐다. 한 관측값을 늘린 15,360건에서 자기 축은 내려가지 않고 다른 축은 그대로였다. 실제 노트를 추가하면 새 화음이나 다른 간격이 만들어지므로 모든 편집에서 원래 동작까지 보존된다고 가정하지 않는다.

## 손에 걸리는 부담을 재는 방법

[effort.hpp](effort.hpp)는 스크래치를 제외한 첫 건반부터 시각을 세고 7개 건반별 이전 타격과 현재 건반 묶음을 비교한다. 7키에서 쓰는 명칭은 [Etterna 4키를 참고한 D의 해석](../etterna/README.md)을 따른다.

| 축 | 관측하는 동작 |
| --- | --- |
| NOTES | Jumpstream·Handstream. 화음을 포함하는 이동, 새 건반 수, 한쪽으로 몰리는 동시치기 |
| DELAY | Stream. 단음 이동, 앞의 맥박에서 비트를 더 잘게 쪼개는 동작과 간격 변화 |
| JACK | Jackspeed. 한 손가락의 빠른 재타와 주변 화음 폭이 바뀌어도 유지되는 연타 |
| CHORD | Chordjack. 공유 건반이 있는 화음의 재타, 놓았던 그립으로 돌아오는 동작 |
| TECH | 간격이 고르지 않은 재입력, 비는 박과 그립 폭 변화, 규칙적으로 되풀이되는 운지와의 차이 |
| SCRATCH | 회전, 재회전, 홀드, 키보드와 비트콘 양쪽의 건반 병행 및 손 분담 |

건반은 매 타격마다 직전 부담에 exp(−경과시간/회복시간)를 곱하고 새 부담을 더한다. 0.38·2.8·17초는 회복 속도를 정하는 상수다. 구간이 몇 초 이상이어야 한다는 조건은 없다. 8가지 동작량별로 세 회복 상태의 최고치, 제곱 누적량의 제곱근, 그 순간의 건반 병행 압력을 기록한다. SCRATCH는 보존된 6개 신호별 1·4·12초 이동 최댓값을 쓴다. 뒤의 휴식이 앞의 스크래치를 희석했던 전곡 평균은 제외했다.

[score.hpp](score.hpp)의 points는 축 하나와 그 축의 관측 40칸만 받는다. 학습 단위로 나눈 값 x에 √x, 1까지 선형이고 이후 1+log(x)인 함수, 2x²/(1+x²), 3x/(2+x)를 적용한다. [음수가 없는 계수](response.hpp)로 합산하고 양의 거듭제곱과 고정된 증가 곡선을 거쳐 0.01점으로 반올림한다. 0은 0이고 끝점 너머도 계속 증가한다. 곡별 상한이나 축별 할당량은 없다.

[학습](train.py)에서는 주축·공동주축·보조축·동작 메모를 구분하고 서로의 순위도 비교한다. 사람 판정 101개와 그 곡군 밖의 사용자 예시 두 개, 순서만 지정한 합성 연습 48개를 사용했다. 학습 자료의 최고점과 지력 기준은 [고정 눈금](calibration.py)을 구할 때만 사용한다. 게임은 해당 차분의 ID·난도·인원·다른 축 점수를 points에 넘기지 않는다. ★1 Akasagarbha는 NOTES 270.22, ★19 Satori는 NOTES 622.03, DELAY 580.03, JACK 522.10, SCRATCH 512.70이다. 둘 다 학습 예시다.

[내장표](results/charts-v53f.tsv.gz)의 249개는 입력 순서가 있다. 5,989개는 시간 순서가 없어 건반 5축을 실측 분포와 건반 압력으로 임시 추정한다. 잠정 점수는 각 축의 증가 곡선 값과 해당 동작·압력의 비음수 회귀값의 기하평균이다. SCRATCH는 18개 실측이 모두 있어 6,238개가 같은 식을 쓴다. 6,173개가 양수이고 스크래치가 없는 65개는 0이다. 게임이 로컬 원본을 읽으면 임시값을 교체하고 radar_v53f_chart에 저장한다. STAMINA·SOF-LAN은 기존 계산을 쓴다. EASY·HARD와 TOTAL 기반 실수 비용, 스킨과 기준 격자는 변경하지 않았다.

## 검증과 한계

| [사용자 판정](results/judgments.tsv) | E 곡군 분리 | F 곡군 분리 | F 순서 가림·곡군 분리 | F 전체 학습 |
| --- | ---: | ---: | ---: | ---: |
| 1위가 지정한 주축에 포함 | 83/97 | 74/97 | 77/97 | 81/97 |
| 26점대 1위 적중 | 11/13 | 10/13 | 11/13 | 11/13 |
| 공동주축 모두 강축 | 10/13 | 5/13 | 6/13 | 7/13 |
| 공동주축과 강축 집합 일치 | 6/13 | 3/13 | 2/13 | 3/13 |
| 모든 주축이 모든 보조축보다 높음 | 38/45 | 35/45 | 38/45 | 37/45 |

[원문](../review/round1.txt) 중 13-06·17-11·23-10·25-07은 주축을 임의로 정하지 않았다. E와 같은 다섯 곡군 분할로 학습과 평가를 분리했다. 검증용 강축은 패턴 6축 최고점의 80% 이상이다. 이 기준은 게임 점수에 관여하지 않는다. 개발 중 검증 결과를 확인했고 사용자가 아는 곡을 고른 사례라서 독립적인 모집단 추정에는 한계가 있다.

- [전문표](results/specialists.tsv)의 다른 검증 곡군에서 강축은 NOTES 241→260/260, DELAY 71→75/76, JACK 45→50/56, SCRATCH 4→4/4다. 해당 표에는 CHORD와 TECH 양성 사례가 없다. 이 표는 약한 보조 근거다.
- [리커맨드 HARD 3.xx~26.xx](results/hard-bands.tsv)는 24개 구간별 8축 최고점 분포와 패턴 6축 1위 수를 제공한다. 26.xx는 38개 중 11개가 1천 명 이상이다. 이들의 보존 기준곡선 값이 비어 있어 아래 오차 집계에서는 빠진다.
- [기존 3.00~26.00 기준곡선과 1천 명 이상 1,090개 대조](results/high-support.tsv)는 OJ5 최상위 근사군과 OJ6·7을 제외했다. 8축 최고점의 절대오차 중앙값은 E 19.57→F 48.29점이다. 100점 초과 이탈은 56→193개로 늘었다. F에서 과대 67개, 과소 126개다. 시각이 있는 186개는 56→58개, 나머지 904개는 0→135개다. 별도 reserved 197개는 10→30개다. 이탈 수는 연주 실패율이 아니다.
- [요약](results/summary.json)과 개별 판정에서 09-07·11-05의 복합 주축과 07-08·23-02의 JACK을 먼저 살펴야 한다. 기준곡선 밖 OJ8 차분 3dc2a861의 SCRATCH 5,103.56도 외삽이 지나친 사례다.

## 재현

저장소 루트에서 [C 복원](../risk/README.md) 후 실행한다. 비교 환경은 C++17, SQLite 개발 파일, NumPy 2.3.5, SciPy 1.17.0, scikit-learn 1.8.0이다. 365열 원자료를 다시 수집할 필요가 없다.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
P=v53/independent
sha256sum -c "$P"/SHA256SUMS.txt
cp -R restore/native native-D
python v53/etterna/install.py native-D
c++ -std=c++17 -O2 -Inative-D/LR2/chart_radar "$P"/replay.cpp -o measure-F
python "$P"/train.py ./measure-F
c++ -std=c++17 -O2 -DFITTED -Inative-D/LR2/chart_radar "$P"/replay.cpp -o replay-F
python "$P"/verify.py ./measure-F ./replay-F
cp -R native-D native-E
python v53/attribution/install.py native-E
cp -R native-E native-F
python "$P"/install.py native-F
H=native-F/LR2/chart_radar
c++ -std=c++17 -O2 -I"$H" -DDIRECT_ONLY "$P"/ablate.cpp -o direct-F
python "$P"/controls_f.py ./direct-F
python "$P"/phrases.py ./direct-F
c++ -std=c++17 -O2 -I"$H" "$P"/isolation.cpp -o isolation-F
./isolation-F
mkdir -p table-F
gzip -dc "$P"/results/charts-v53f.tsv.gz > table-F/charts-v53f.tsv
c++ -std=c++17 -O2 -I"$H" "$P"/catalog_check.cpp -lsqlite3 -o table-check-F
./table-check-F table-F
for test in separation_check grip_check v47_runtime_check
do
    c++ -std=c++17 -O2 -I"$H" "$H/tests/$test.cpp" -lsqlite3 -o "$test"
    "./$test" "$test-cache"
done
```

원본 직접 대조는 검증된 249개가 MD5.bms로 있는 디렉터리에서 한다. 원본은 재배포하지 않는다. 보존 사건을 첫 건반 기준으로 맞출 때 생기는 ±1μs 차이 10,954건을 key-clock.tsv.gz에 기록했다. 이를 다시 만들 때만 clock.cpp로 시각을 출력하고 clock.py에 그 TSV를 넘긴다.

```sh
./replay-F verified-bms/*.bms > direct-scores.tsv
python "$P"/verify.py ./measure-F ./replay-F direct-scores.tsv
c++ -std=c++17 -O2 -I"$H" v52/replay_one.cpp -lsqlite3 -o game-F
python "$P"/controls_f.py ./direct-F --game ./game-F verified-bms
for m in E F
do
    c++ -std=c++17 -O2 -I"native-$m/LR2/chart_radar" "$P"/ablate.cpp -o "ablate-$m"
    "./ablate-$m" verified-bms/*.bms > "pairs-$m.tsv"
done
python "$P"/paired.py pairs-E.tsv pairs-F.tsv
```
