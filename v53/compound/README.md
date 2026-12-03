# 복합채보의 타속과 지속시간

기존 Windows v53C가 실제로 표시하는 축, 공개 평가자가 언급한 패턴, BMS에서 직접 측정한 동작을 차분 MD5로 연결했다. 6,238개의 보존 실측과 내장표를 사용한다. 155개는 원본을 확인해 시간 정보를 추가했다. 현재 게임 다운로드는 v53/builds의 C다.

## 몇 초를 먼저 정하지 않고 구간 찾기

`profile.py`의 `event_timing`은 채보에서 해당 손동작이 일어난 시각을 직접 사용한다. 1번 건반 연타를 예로 들면 이 건반의 연속 두 타 사이마다 재입력 속도를 구한다. 같은 타이밍에 다른 손으로 친 노트 때문에 이 건반의 연타가 끊어지지 않는다. 각 관측 속도 이상을 유지한 가장 긴 구간의 시작·끝·지속시간을 기록한다. 가장 긴 구간이 바뀌는 지점만 저장해도 임의의 양수 속도에서 최장 길이를 복원할 수 있다. 같은 길이의 구간 여럿과 휴식을 사이에 둔 반복 구간은 `--rate`로 모두 조회한다. 길이 또는 속도의 기본 난이도 경계는 없다.

- `lane_1`~`lane_7`은 해당 건반만 따라간다. `same_key`는 인접한 두 건반 입력 행에 공통으로 등장한 건반의 개수를 센다. `moving_grip`은 여러 건반을 동시에 칠 때 공통 건반을 남기고 다른 건반을 빼면서 새 건반을 더하는 변화다. `uneven_new_key`는 양옆 간격보다 짧은 간격에 들어온 새 건반 수에 간격 차의 비율을 곱한다. 그립 변화·시차는 각각 CHORD·DELAY에 쓸 수 있는 일부 근거다.
- 두 번의 입력 사이에서만 속도를 구한다. 한 번에 세 키를 누르면 `onset_load`에 3키 동시치기가 남는다. 시작 전과 마지막 입력 후에 임의의 시간을 붙이지 않는다. 손별 값은 중앙 건반의 왼손·오른손 배정을 각각 계산한다. 이 자료는 건반·스크래치 입력 시작점을 기록하며, 실제 사용한 운지와 롱노트의 유지 부담은 별도 측정이 필요하다.
- `--require`에 동작과 비교 속도를 두 개 이상 지정하면 모든 조건이 같은 시간에 겹치는지, 곡의 다른 곳에서 나타나는지 구분한다. 낮은 비교 속도에서는 긴 간격도 구간에 포함될 수 있다. 이 길이만으로 어려움이나 피로도를 매기지 않는다.

| 새 자료 | 내용 |
| --- | --- |
| results/key-events.tsv.gz | 원본 155개, 174,405개 입력 시각·7건반 비트·스크래치. 첫 입력이 0이며 출력 정밀도는 1µs |
| results/event-frontiers.tsv.gz | 17가지 동작에서 속도별 최장 지속시간이 바뀌는 37,905개 지점 |
| results/event-controls.tsv, event-checks.json | 합성 BMS 9개, 전수 열거와 38,220회 대조, 원본 전체의 시간 이동 및 세 배 변환, 고표본 사용자 평가 사례 |

실제 예로 The Lady Is A Trump[ANOTHER]는 보존 자료상 관측 인원 19,782명, 공식 HARD 10.27이다. 공개 평가에는 JACK이 있고 C에서 최고점의 80%에 든 축은 DELAY 하나다. 1번 건반에서 초당 5회 이상이 이어지는 최장 구간은 24.527687~36.742671초로, 12.214984초 동안 64타다. 5회는 이 사례의 조회 조건이며 전체 곡의 JACK 판정선으로 쓰지 않는다.

```sh
python v53/compound/profile.py --md5 afc2ca303065298c51f43f249e26ebff --movement lane_1 --rate 5
python v53/compound/profile.py --md5 330913db5edca6306dbd0443e351bb91 --require moving_grip 8 --require uneven_new_key 1
```

아래 명령은 새로 컴파일한 추출기와 sample.tsv의 MD5로 검증한 155개 원본을 사용한다. 각 파일명은 소문자 MD5와 .bms로 구성한다. 검증 시 같은 입력 순서와 기존 보존표가 필요하다.

```sh
./pattern-time /path/to/verified/*.bms > extracted.tsv
python v53/compound/event_timing.py extracted.tsv v53/compound/results
python v53/compound/event_checks.py ./pattern-time extracted.tsv v53/compound/results
```

## 기존 게임·평가 자료

| 자료 | 범위와 단위 |
| --- | --- |
| results/charts.tsv.gz | 6,238차분의 8축 점수, 6주축 중 1위, 최고 주축의 80% 이상인 모든 축, 전문표와 공개 평가에서 언급된 동작 |
| results/combinations.tsv | 70%, 80%, 90% 기준에서의 모든 조합. 공식 HARD 정수대별 및 1천명 이상 3.00 이상 27.00 미만 구간도 별도 집계 |
| results/five-pattern-combinations.tsv | 사용자가 지정한 NOTES·JACK·CHORD·SCRATCH·DELAY 다섯 패턴 안에서만 최고점과 조합을 다시 집계한다. TECH 제외 |
| community-tags.tsv, sources.json | 공개 태그·서술에 나온 차분별 동작과 MD5, 출처. 1,025차분. GUI의 여섯 축과 대응시키기 어려운 일반 동시치기와 축 연타 맥락은 SIMULTANEOUS와 ANCHOR로 분리 |
| results/mentions.json | 언급된 동작 수별로 해당 축 전부가 게임 80%선 안에 들어온 수. 그래프의 정확도나 미언급 동작의 오탐률을 나타내지 않는다 |
| results/events.tsv.gz | 155차분, 채보 첫 입력 기준 시각(초)과 동작별 접촉 수. 음원·키음은 포함하지 않는다 |
| results/time-scales.tsv.gz | 0.5·1·2·4·6·12·15·30·60·90초의 초당 최대 횟수와 시작 시각, 그 창에서 순간 강도가 70% 이상이었던 시간 |
| results/continuous.tsv.gz | 순간 타속 최고값, 기준 강도를 연속해서 넘긴 최장 시간·시작·끝, 구간 수, 전체 합계. 실측된 패턴이 없는 축에는 구간이 0개 |
| results/overlap.tsv.gz | 각 동작이 자신의 순간 최대 강도의 70% 이상인 시간대가 다른 동작과 겹친 초 수. 곡 내 다른 구간에서도 각자 나타날 수 있다 |
| results/duration-controls.tsv, game-duration-controls.tsv | 동일 길이 150초로 만든 10개 대조 채보의 시간 측정과 실제 v53C 점수 |
| results/player-validation.* | 고표본 이탈·비교 56쌍에서 곡군 5분할로 실제 선수의 램프 달성률 및 공식 난도와 대조한 결과 |

전수 6주축은 NOTES·TECH·DELAY·JACK·CHORD·SCRATCH다. STAMINA와 SOF-LAN은 독립축이다. 80%는 기존 빌드와 결과를 비교하는 표시 진단선이다. 전문표 두 곳에 등록된 96개 중 23개가 두 축 모두 상위 2위였고 11개만 두 축 모두 80% 이상이었다. 순위와 축의 실제 높이는 다른 지표다. 커뮤니티 태그는 이용자가 체감한 동작의 예이며 곡 전체의 주된 난점인지까지 일률적으로 판정하지 않는다. 같은 차분에 여러 소스가 있으면 중복 제거하고 언급을 합친 값도 제공한다.

## 기존 고정 창 방식 재현

일반 키 재사용 간격 240ms 이상인 타수(fresh_keys), 160ms 이내 같은 키 재타(quick_rehits), 게임 v50의 분리 타이밍 압력 및 v51의 변화 그립 압력이 각각 0.15 이상인 입력 행(split_rows, grip_rows), 스크래치 입력을 센다. 두 압력을 같은 입력 행에서 모두 관측하면 grip_and_split_rows에도 기록한다. 가운데 키를 왼손에 배정한 경우와 오른손에 배정한 경우의 실제 손별 건반 타수도 남긴다. 시각·동작 측정값을 어느 장비에서든 통용되는 난이도 점수로 해석할 수는 없다.

지정한 길이에서 입력이 가장 많은 구간은 실제 이벤트 시각을 기준으로 찾는다. 채보가 창보다 짧으면 해당 길이 행을 생성하지 않는다. 연속 유지 시간은 0.5초 이동창 안의 발생률이 기준을 넘은 구간의 합집합에서 구한다. 임의의 시간 격자로 시작점을 반올림하지 않는다. 초당 절대 횟수로 여러 곡을 같은 강도에서 비교하거나 각 곡 최고 강도의 50·70·90%에서 강약 구조를 살펴볼 수 있다. 기준 아래로 내려간 시간이 있으면 구간을 분리한다. 여기서 휴식은 해당 동작 기준의 중단이며 사람의 피로가 모두 회복됐다는 뜻은 아니다.

## 조회와 재현

저장소 루트에서 실행한다. 시간 정보가 없는 내장 차분의 MD5를 조회하면 게임 점수와 태그를 반환하고 직접 측정은 비워 둔다. 보관한 events.tsv.gz로 다른 강도 기준과 시간 길이를 다시 적용할 수 있다.

```sh
python v53/compound/profile.py --md5 330913db5edca6306dbd0443e351bb91 --action split_rows
python v53/compound/duration.py v53/compound/results/events.tsv.gz out --rate quick_rehits 12 --window 18
```

새 원본은 C++17과 v53/risk/README.md의 C 헤더 복원이 필요하다. 빌드에 사용하는 게임 버전은 c765f8d5다. 새 BMS에는 실제 파일 내용의 MD5를 계산하고 헤더의 랜덤 시드 규칙을 동일하게 적용한다.

```sh
c++ -O2 -std=c++17 -Irestore/native/LR2/chart_radar v53/compound/windows.cpp -o pattern-time
python v53/compound/profile.py --bms sample.bms --extractor ./pattern-time --action quick_rehits --rate 12
python v53/compound/controls.py ./pattern-time out --game ./game_replay
python v53/compound/audit.py
python v53/compound/player_test.py
```

원본 재현에는 sample.py로 고정 선정한 MD5 및 검증 상태를 보관한다. 공개 평가 스냅샷을 재추출하려면 sources.json의 두 JSON을 getaji.json과 mochi.json으로 저장해 community.py에 그 폴더를 전달한다. 시점이 달라지면 원본 해시가 달라질 수 있으며 사용한 파생 태그는 이미 저장했다. 외부 평가에 일반 동시치기가 있다는 이유로 특정 차분을 CHORD 또는 정답 라벨로 게임에 입력하지 않는다.
