# 7키 레이더 8축 재검측 후보 D

보존한 6,238차분의 365열 실측으로 여덟 축을 재계산했다. 원본 BMS를 확인한 157개에서는 표 계산, 게임의 직접 계산, SQLite 재조회가 표시 정밀도인 0.01점에서 모두 일치했다. 새 후보의 자료와 소스는 이 폴더에 있으며 Windows 배포본은 v53/builds의 C다.

| 차분 | 관측 인원 | 공식 HARD | NOTES C → D | DELAY C → D | SCRATCH C → D |
| --- | ---: | ---: | ---: | ---: | ---: |
| ★1 Akasagarbha └(┐┘)┌ | 17,864 | 3.85 | 157.58 → 185.91 | 185.91 → 111.84 | 28.34 → 82.97 |
| ★19 Satori ～3rd EyEs -EXTRA- | 5,291 | 22.62 | 197.99 → 733.55 | 733.55 → 362.38 | 252.66 → 699.38 |

Akasagarbha의 건반 입력 858행 중 268행이 2키, 148행이 3키 이상이다. 인접한 두 동시치기 사이에 공통 건반이 없었던 경우가 173회, 있었던 경우가 43회다. Satori는 1,353행 중 각각 651행과 460행이었다. 동시치기에서 다음 동시치기로 옮겨가는 1,039회 중 965회는 공통 건반이 없었다. 스크래치는 258회이며 건반과 같은 순간에 들어온 것이 236회다. 곡명 일부가 일치하는 ANOTHER·DELAY 차분을 제외하고 파일 해시를 대조했다. [Akasagarbha 차분과 사용자 평가](https://w.atwiki.jp/bms_progress/pages/14.html) · [Satori 차분과 파일 해시](https://bmssearch.net/patterns/e5a6b15cdba1643f7cd11b98f2a04e0bfe62447100f35df675a02b30689e78da)

## Etterna와 축의 대응

| OpenLR2 | 4키 모티브 | 실제 구분에 쓴 근거 |
| --- | --- | --- |
| NOTES | Jumpstream, Handstream | 단음과 2키·3키 이상 동시치기가 이어지며 다음 화음으로 손을 옮기는 부담. 4키 JS와 HS는 각각 2키·3키 입력 비중과 재타 맥락을 사용한다. [JS](https://github.com/etternagame/etterna/blob/2d706147cc4bcf95a8ceb24dc4f4129be207f803/src/Etterna/MinaCalc/Agnostic/HA_PatternMods/JS.h) · [HS](https://github.com/etternagame/etterna/blob/2d706147cc4bcf95a8ceb24dc4f4129be207f803/src/Etterna/MinaCalc/Agnostic/HA_PatternMods/HS.h) |
| DELAY | Stream | 다른 건반으로 이어지는 단음 흐름. 규칙 계단도 이 축에 들어간다. 4키에서는 단음 비중과 실제 재타 횟수를 함께 쓴다. [Stream](https://github.com/etternagame/etterna/blob/2d706147cc4bcf95a8ceb24dc4f4129be207f803/src/Etterna/MinaCalc/Agnostic/HA_PatternMods/Stream.h) |
| CHORD | Chordjack | 고정 또는 변화하는 화음의 재타. 동시치기 폭과 연달아 공유한 건반을 함께 본다. 4키 CJ는 화음 입력량, 실제 재타, 코드스트림을 시사하는 전환을 각각 반영한다. [CJ](https://github.com/etternagame/etterna/blob/2d706147cc4bcf95a8ceb24dc4f4129be207f803/src/Etterna/MinaCalc/Agnostic/HA_PatternMods/CJ.h) |
| JACK | JackSpeed | 코드잭 이외의 같은 건반 재입력과 미니잭. 한쪽 손의 반복과 각 손가락의 재입력 간격이 중요하다. [MinaCalc의 손별 Jack 난도](https://github.com/etternagame/etterna/blob/2d706147cc4bcf95a8ceb24dc4f4129be207f803/src/Etterna/MinaCalc/MinaCalc.h) |
| SCRATCH | BMS 턴테이블 | 회전 입력, 반복, 건반과 턴테이블의 병행. 키보드 입력과 비트콘 운지의 실제 차이는 v53/human과 v53/risk의 장비별 대조를 이어 쓴다. |
| TECH | 잔여 부담 | 다섯 패턴이 같은 시점에서 설명하지 못한 부담으로 계산한 C 값을 이어 쓴다. |
| STAMINA | 지속 부담 | 휴식을 두고 끊은 재타와 연속 재타를 실제 게임 경로로 비교한다. |
| SOF-LAN | BPM·STOP·스크롤 변화 | 채보 속도 변화 전후의 읽기 부담을 사용한다. |

Etterna의 7키 전용 경로에는 4키 전용 JS/HS와 다른 보정이 있다. 저장소 동봉 MinaCalc527을 7키 전체와 1~4번·4~7번 건반에 각각 적용했다. 4키 두 번의 계산은 가운데 키를 공유하므로 점수를 더할 수 없다. 두 예시의 7키 Stream/Jumpstream/Handstream은 각각 16.79/18.02/19.42, 24.01/25.11/30.10이다. 4키 양쪽의 축별 큰 값으로도 두 곡 모두 Jumpstream이 Stream보다 높다. Mina 점수에는 턴테이블을 넣지 않았다. 과거 Actions의 1,710개 결과를 네 원본 ZIP 해시로 확인해 보존했다. 두 곡을 이번 환경에서 직접 계산했을 때 7키의 8개 값은 기존 출력과 일치했고 4키 투영에서는 최대 0.082 MSD 미만의 차이가 있었다. 원인은 확정하지 않았다. [7키 원본 코드](https://github.com/etternagame/etterna/blob/2d706147cc4bcf95a8ceb24dc4f4129be207f803/src/Etterna/MinaCalc/UlbuSevenKey.h) · [Etterna 4키 계산 경로](https://github.com/etternagame/etterna/blob/2d706147cc4bcf95a8ceb24dc4f4129be207f803/src/Etterna/MinaCalc/Ulbu.h) · [원래 측정 실행](https://github.com/frfr4/LR2-indicator/actions/runs/46118579100)

## 계산과 검증의 범위

전체 후보는 복구 실측의 건반 단독 압력 120열과 양손·턴테이블 측정값을 사용한다. 세 가지 관측 길이의 분포를 연속값으로 결합하며, 일정 시간 이상이어야 특정 축이 된다는 분류 조건은 없다. 키 개수, 같은 손의 동시 입력, 연속 행의 공유 건반과 바뀐 건반, 미니잭, 스크래치 자체와 건반의 동시 부담으로 세 개의 로지스틱 모델을 학습했다. NOTES/DELAY 상대 선호는 두 전문표 중 하나에만 등록된 개발 곡군, JACK 및 SCRATCH는 전문표와 공개 평가에 언급된 동작을 사용한다. 미언급 곡에는 실제 양성도 있으므로 모델의 출력은 실제 플레이어의 정답 확률로 해석할 수 없다. 두 예시와 The Lady Is A Trump, Gamegame의 전체 곡군을 학습에서 제외했다. 파일명·곡명·공식 HARD·인원·전문표 등록을 런타임 점수 식에 입력하지 않는다.

시간이 보존된 157개는 실제 건반 행을 순서대로 따라가며 동시치기 흐름, 단음 스트림, 인접 단일키 재타, 동시치기 재타의 속도별 연속 구간을 추가로 측정했다. 다른 건반이 사이에 낀 한 건반의 연타는 v53/compound의 lane_1~lane_7을 같이 본다. 전체 6,238개의 쌓아 둔 분포만으로는 곡의 어느 부분에 두 동작이 겹쳤는지 복원할 수 없다. 초당 타수나 지속시간 하나를 난이도 점수와 동일시하지 않는다.

6주축 1위 분포에서 NOTES는 2,333→3,127, DELAY는 1,801→1,007, CHORD는 1,361→1,367, JACK은 562→555, SCRATCH는 168→169, TECH는 13→13이다. 1등의 개수 자체는 정확도를 나타내지 않는다. 전문표 두 축 동시 등록 96개에서 두 축 모두 80%선 이상은 11→21, 모두 상위 2위는 23→34다. 학습에 쓰지 않은 holdout의 전문표 양성에서 NOTES 강축 적중은 155→205/260, JACK 33→44/56, DELAY 77→73/80, SCRATCH 3→4/4다. 공개 평가에 DELAY가 명시된 전체 169개에서는 148→113으로 후퇴했다. 일반 乱打는 Jumpstream 정답, ディレイ는 모든 단음 Stream 정답으로 단정할 수 없다. CHORD 전문표 8개는 모두 예약 곡군으로 별도 독립 양성은 없다.

C와 D의 절대 최고점과 예상 EASY/HARD가 같아 이전 고표본 3~26의 100점 초과 이탈 56개가 남는다. 31개 등급의 원본 HARD/레이더 동시 검사는 발광 552/1,006, 오버조이 135/226으로 이전과 같다. 7키 원본이 있는 157개에서는 실제 게임 선택용 계산 및 SQLite 재개 시 여덟 축과 양 램프를 대조했다. 장비별 개인 운지나 TOTAL 위험을 이번에 새로 학습하지 않았다. 같은 Jumpstream에 스크래치를 추가한 합성에서는 건반 NOTES도 196.59→287.58로 높아졌다. 키보드 단독 부하를 일정하게 유지하는 문제와, Handstream 뒤에 Jack이 따로 나오는 합성에서 차분 전체 점수가 앞 구간의 NOTES를 약하게 표시하는 문제가 남았다. 게임 배포 승격을 보류했다.

## 결과 파일

| 파일 | 용도 |
| --- | --- |
| results/charts.tsv.gz, charts-v53d.tsv.gz | 6,238차분의 C와 D 비교, 게임 형식 D 카탈로그 6,238행 |
| results/examples.json | 두 지정 차분의 원본 해시, 동시치기·스크래치 수, Mina 직접 출력, 8축 전후 |
| results/onset-counts.tsv.gz, onset-runs.tsv.gz | 157차분의 행 구조와 고정된 지속시간 경계가 없는 동작 구간 |
| results/example-events.tsv.gz | 지정 두 곡의 시간·건반 마스크. 기존 155개는 v53/compound/results/key-events.tsv.gz |
| results/mina-reference.tsv.gz, mina-sources.json, mina-agreement.tsv | 기존 1,710개 Mina 7키 전체·4키 투영, 원본 해시, NOTES 대 DELAY 순서 일치 및 표본 수 |
| results/pattern-checks.tsv, hard-bands.tsv, controls.tsv, summary.json | 상대 강축의 적중, 리커맨드 HARD 3.xx~26.xx 구간별 8축 분포, 합성 BMS 16개, 전수·게임 대조 |

## 재현

저장소 루트에서 실행한다. 모델 재학습에는 NumPy 2.3.5와 scikit-learn 1.8.0을 사용했다. 분류기 실행에는 저장한 가중치를 쓴다. 측정기는 v53/risk/README.md에 따라 복원한 **C 헤더**에 컴파일한다. 새 BMS 이름과 MD5는 profile.py가 자동 처리한다.

```sh
OPENBLAS_NUM_THREADS=1 python v53/etterna/train.py
c++ -O2 -std=c++17 -Irestore/native/LR2/chart_radar v53/etterna/replay.cpp -o radar-remeasure
python v53/etterna/profile.py --md5 cbc08ef2b41334af24e7ddd8e350d7f8
python v53/etterna/profile.py --bms sample.bms --extractor ./radar-remeasure
python v53/etterna/check_controls.py ./radar-remeasure out-controls.tsv
python v53/etterna/audit.py ./radar-remeasure
```

C 소스의 별도 복사본에 install.py를 실행하면 선택 화면에서 사용하는 ChartCatalog가 D 계산을 호출한다. 전수 카탈로그 사용 시 charts-v53d.tsv.gz의 압축을 풀어 이 후보의 charts-v53.tsv로 사용한다. C로 컴파일한 비교 측정기를 그대로 보관한다. D 헤더는 게임용이고 비교 측정기의 기준 헤더는 C다. 7키 D 캐시는 전용 테이블을 사용한다. 게임 대조에는 v52/replay_one.cpp가 생성한 최초 계산과 재개 결과를 사용한다.

```sh
cp -R restore/native native-D
python v53/etterna/install.py native-D
c++ -O2 -std=c++17 -Inative-D/LR2/chart_radar v52/replay_one.cpp -lsqlite3 -o game-replay-D
mkdir -p cache-D
./game-replay-D cache-D game.tsv inputs/*.bms
./radar-remeasure inputs/*.bms > direct.tsv
python v53/etterna/audit.py ./radar-remeasure --direct direct.tsv --game game.tsv
python v53/etterna/onsets.py v53/etterna/results/example-events.tsv.gz
```
