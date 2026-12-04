# 7키 노트 점유 시각 복원

기존 `clocks`의 건반·스크래치 타건행에는 LN 끝 시각이 없다. 원본 BMS의 MD5를 검산한 뒤 v53S 선곡 분석기가 사용하는 `decodeChart(path,7,seed,&tempo)`에서 원래 레인별 노트의 시작·끝을 다시 읽는다. 기존 타건행의 예측값에서 지속시간을 추정하지 않는다. 공개 저장소에는 추출 코드와 집계만 보관한다. [전체 집계](results.json)

개발용 1,396곡군의 2,027개 차분 모두 S 건반·전체 타건행이 기존 시계와 일치했다. 5,343,215개 판정 노트 중 건반 LN은 7,227개, 스크래치 LN은 623개였다. LN이 있는 차분은 468개(401곡군)였다. 건반 LN 꼬리 4,281개와 스크래치 LN 꼬리 503개는 종료 시각에 새 판정 누름이 없었다. 그중 각각 123개와 18개는 마지막 누름 뒤에 끝났다. 외부 6개에서는 건반 LN 101개를 복원했으며 스크래치 LN 실물 검증은 개발군 234개 차분에서 이뤄졌다.

## 입력과 출력

`events.hpp`의 `chart_radar::event_sidecar::read(path,catalogSeed(md5))`는 게임과 같은 MD5 앞 8자리 시드를 사용한다. `Timeline.chart.notes`, `Timeline.judged`, `Timeline.edges`, `Timeline.tempo`를 C++ 연구 코드에서 바로 사용할 수 있다. 파일명 MD5와 실제 내용·SHA 검산은 `extract.py`가 수행한다. API를 직접 쓰는 호출자는 별도로 원본을 검증해야 한다.

| 비공개 JSON 필드 | 의미 |
| --- | --- |
| `notes` | 각 행은 원래 레인, 시작 초, 끝 초, 시작의 절대 박자, S 게이지 판정에 포함되는지 여부다. 0~6은 건반, 7은 스크래치다. |
| `edges` | 각 행은 절대 초, 판정 누름, LN 시작, LN 종료, 시각 직전 점유, 시각 직후 점유다. 각 마스크의 하위 7비트가 건반, 비트 7이 스크래치다. |
| `total`, `rank`, `gauge_heads` | S 파서가 실제로 읽은 TOTAL과 판정 랭크, 게이지 노트 수다. 원본의 소수 TOTAL은 S와 같이 정수로 읽는다. |
| `bpm_time`, `bpm_beat`, `changes` | 시간·박자 기준 BPM 변경, S가 디코드한 변속·정지 이력이다. |
| `md5`, `source_sha256`, `legacy_sha256`, `seed` | 원본 식별자, 원본 SHA-256, S의 건반·전체 타건행 직렬화 SHA-256, 분기 시드다. |

일반 노트는 시작과 끝이 같다. LN 채널과 LNOBJ 모두 S가 해석한 끝 시각을 보존한다. 동일 시각·동일 레인의 중복은 S의 병합을 따른다. 같은 레인의 LN 진행 중이나 **끝과 정확히 같은 시각**에 있는 별도 누름은 `notes`에 판정 제외 표식으로 남긴다. `edges`에서는 종료를 반영하고 다른 레인의 새 점유를 더한다. 마지막 누름 뒤의 해제와 누름 없는 해제도 독립 행으로 남긴다. 해제 시각은 차분이 요구하는 시각이다. 플레이어의 실제 물리적 손뗌, 사용 손가락·장비, 탭의 누름 지속시간은 추정하지 않는다. 디코더가 제공하는 박자는 노트 머리 기준이다. LN 꼬리의 초 단위 시각은 원본의 BPM·STOP을 반영한다.

`counts.key_heads_during_key_hold`와 `keys_while_scratch_held`는 해당 시각 전부터 이어지고 그 시각에 끝나지 않은 건반·스크래치 LN이 있을 때 새로 누른 건반 수다. 여러 레인이 동시에 눌리면 각각 센다. 손·손가락을 특정하는 자료로 사용하려면 원래 레인을 물리 위치와 장비 조건에 대응시켜야 한다.

공개 집계의 `hold_durations`는 노트별 지속시간(초)의 10백분위·중앙값·90백분위·최댓값, 같은 시각에 새 판정 누름이 없던 꼬리 수, 차분의 마지막 판정 누름 뒤에서 끝난 꼬리 수다. 두 종류의 꼬리 수는 LN별로 센다. `release_only_rows`는 여러 꼬리가 같은 시각에 끝나면 한 행으로 센다.

## 재현

리포지터리 루트에서 `S_HEADERS`를 v53S까지 적용한 OpenLR2의 `LR2/chart_radar`로 지정한다. `PRIVATE`는 기존 재현 데이터 상위 비공개 디렉터리, `EV`는 이번 비공개 출력 폴더다. 개발용 원본만 `identifiability-sources/charts`에 두고 외부 배포본 6개는 `coverage`에 둔다.

```sh
S_HEADERS=/workspace/work/OpenLR2-S/LR2/chart_radar
PRIVATE=/workspace/work/openlr2-private
EV="$PRIVATE/identifiability-events"
SRC=v53/identifiability/events
mkdir -p -m 700 "$EV"
c++ -std=c++17 -O2 -I"$S_HEADERS" -I"$S_HEADERS/../../dep/sqlite" "$SRC/extract.cpp" -o "$EV/extract" -l:libsqlite3.so.0
c++ -std=c++17 -O2 -I"$S_HEADERS" "$SRC/layouts.cpp" -o "$EV/layouts"
python -BS "$SRC/extract.py" "$EV/extract" "$EV/sidecars" "$PRIVATE/coverage" --report "$EV/coverage.json"
python -BS "$SRC/extract.py" "$EV/extract" "$EV/sidecars" "$PRIVATE/identifiability-sources/charts" --clocks "$PRIVATE/repro/run/clocks" --require-match --report "$EV/development.json"
python -BS "$SRC/controls.py" "$EV/extract" "$EV/layouts" "$EV" --coverage "$PRIVATE/coverage" > "$EV/controls.json"
python -B "$SRC/publish.py" "$PRIVATE/repro/run/s_inputs.npz" "$EV" "$PRIVATE/coverage/sources.json"
```

`extract.py`는 POSIX 파일 잠금을 사용하며 별도 Python 패키지가 필요 없다. 마지막 `publish.py`만 NumPy가 필요하다. 비공개 원본이 없어도 `controls.py`에서 `--coverage`를 생략하면 합성 채보와 손·덱 전수 검사를 실행할 수 있다. 각 차분을 검산한 후 원자적으로 `sidecars/<추출기 바이너리 SHA256>/<검산 코드 SHA256>/<MD5>.json.gz`에 쓰므로 중단한 명령을 재실행할 수 있다. 실패 차분과 원인은 비공개 보고서에 남고 프로세스는 실패 코드로 끝난다. C++ 입력은 이미 7키라고 확인된 원본 차분이다.

## 검산 범위

- 개발 원본의 기존 시각은 건반 전용(첫 건반이 원점)과 전체(첫 입력이 원점)를 각각 확인했다. Python에서 원본 노트로 독립 투영한 배열을 현재 C++의 타임라인과 직접 대조하고, 두 배열을 합친 해시를 기존 `clocks`에서 같은 방식으로 만든 해시와 대조했다. 누름 병합 범위는 S와 같은 0.5 µs, 공개 시계의 표현 정밀도는 1 µs다. 새 LN 경계에는 이 반올림을 적용하지 않는다.
- 개발 집계의 소속·분리는 NPZ에서 원곡군, MD5, 개발 여부만 읽어 검사했다. 외부 6개는 배포본 출처 해시를 확인했다. 이 집계는 노트 입력 충실도 검사이며 난이도 정답이나 새로운 모델 적합을 포함하지 않는다.
- 외부 6개 및 합성 1개에서 6배치의 BMS 채널을 직접 옮겨 S로 재디코드했다. 각 레인의 시작·끝·박자·판정 여부, 점유와 해제 시각, 게이지와 변속이 원래 순열과 일치했다. 배치 문자열은 물리 왼쪽부터 놓이는 원래 레인 번호다. 스크래치 채널 16/56을 건반과 함께 옮기지 않는다.
- 고정 스크래치 미러와 덱 전체 반전은 별도 C++ 검사다. 키보드·비트콘 각각에서 고정 덱은 건반을 역순으로 재배치하면서 스크래치를 왼손에 유지한다. 덱 전체 반전은 키 순서, 양손과 스크래치 쪽을 함께 뒤집는다. S 손가락표에 대해 모든 8비트 입력·점유 마스크를 대조했다. 양손 좌우 교환의 일치 여부와 고정 덱과 차이가 나는 경우를 각각 센다.
- 합성 차분은 일반 스크래치·스크래치 LN, 건반 LN 채널·LNOBJ, 같은 레인의 LN 내부/끝 중복, 앞선 LN 해제와 다른 레인 동시 누름, 마지막 단독 해제, BPM 및 STOP을 검산한다. 새 스크래치 꼬리만 옮겼을 때 종전 양쪽 시계는 같고 점유 이력은 달랐다. 종료 없는 LN·잘못된 MD5·기존 시계 누락/불일치는 거부하며 정상 차분은 재시작 후 그대로 읽을 수 있다. 유효한 무노트 차분은 빈 이력을 반환한다.

이 경로는 v53S의 계산용 디코더와 판정 노트 수를 대상으로 한다. 랜덤 분기는 선곡 계산의 시드 하나를 사용하며 실제 플레이의 선택 분기를 알 수 없다. 제작 당시 레인 배치 및 실제 연주 손, 건반 장치 반응시간, Windows 플레이 입력 로그도 이 자료에 들어 있지 않다.
