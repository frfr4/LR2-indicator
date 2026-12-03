# 복합채보의 타속과 지속시간

기존 Windows v53C가 실제로 표시하는 축, 공개 평가자가 언급한 패턴, BMS에서 직접 측정한 동작을 차분 MD5로 연결했다. 6,238개의 보존 실측과 내장표를 사용한다. 155개는 원본을 확인해 시간 정보를 추가했다. 현재 게임 다운로드는 v53/builds의 C다.

## 자료 해석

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

## 시간 측정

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
