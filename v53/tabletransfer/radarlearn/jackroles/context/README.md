# 구간 끝 타건을 기준으로 한 사건 실측

구간을 잘라 독립 채보처럼 읽으면 잘리기 전의 4타가 2타로 보일 수 있다. `--context-range`는 전체 원곡에서 연타와 그립을 분류하고 마지막 타건이 요청 구간에 든 사건을 측정한다. `--events-range`는 같은 C++ 측정 루프가 승인한 사건마다 행 하나를 출력한다. 기존 `--range`는 선택 구간만 연주하는 조건을 그대로 제공한다.

| 동작 | 구간 포함을 결정하는 마지막 타건 |
| --- | --- |
| 짧은 연타 인계 | 뒤쪽 2·3타 묶음의 마지막 타건 |
| 반복 화음 코어 | 같은 건반 둘 이상이 반복된 두 건반행 중 뒤쪽 행 |
| 긴 축연타 | 같은 레인에서 직접 또는 주기 지지가 확인된 네 타 창의 네 번째 타건 |

구간의 시작과 끝은 원속에서 첫 건반 머리를 0초로 한 경과초다. 시작은 포함하고 끝은 다음 구간에 속한다. 98%나 102%로 재생해도 같은 원래 건반행을 선택하고 실제 간격을 재계산한다. 파일명과 카탈로그 시드 규칙은 [기본 측정 설명](../measure.md)과 같다.

`--context-range`의 세 비용은 구간 안에서 끝난 사건의 운동량 4제곱 합을 **구간 안의 전체 건반 머릿수**로 나누어 4제곱근을 취한다. 12가지 손 조건을 각각 계산한 다음 평균한다. `key_heads`가 0인 구간은 여섯 비용·횟수 필드 모두 0이다. 서로 겹치지 않는 구간이 원곡을 전부 덮으면 구간들의 사건 수와 머릿수 합은 전곡과 같다. 비용을 합칠 때는 같은 장비·배치 조건에서 구간 비용의 4제곱에 해당 머리 수를 곱해 더한다. 이미 12조건을 평균한 표시값을 4제곱하면 이 합과 달라질 수 있다.

## 사건 원장

원래 행 번호와 레인 번호의 시작은 1이다. `hit_rows`와 `hit_times_s`가 실제 사건을 이룬 건반행을 발생 순서대로 표시한다. `starts_before_span`은 첫 타건이 선택 시작보다 앞에 있으면 1이다.

- 긴 축연타는 `from_lanes`에 단일 레인을, `hit_times_s`에 네 번의 실제 원속 경과초를 쓴다. `lane_first_hit/lane_last_hit`는 차분 전체에서 그 레인의 몇 번째 누름인지 보여 준다. `chain_first_hit/chain_last_hit/chain_hits`는 휴지로 나눈 같은 레인 후보 묶음 안에서의 순번과 전체 타수다. 각 네 타 창에는 별도의 주기·대칭 검사가 적용된다.
- 반복 화음 코어는 `from_lanes/to_lanes`가 앞뒤의 전체 그립이고 `common_lanes`가 두 그립의 실제 공통 레인이다.
- 짧은 연타 인계는 `from_lanes/to_lanes`가 앞·뒤 묶음의 반복 레인이고 `from_end_row/to_begin_row`가 두 묶음의 경계다. `common_lanes`는 경계 전후에 남는 제삼의 레인만 표시한다. 한 행을 공유한 인계에서는 앞뒤 이웃 그립으로 확인한다.

18·22·23·25번 차분에서 v1·v2 각각 세 속도, 총 24조건을 11구간으로 나눴다. 사건 수와 머릿수가 전곡과 모두 일치했고, 12개 손 조건별 4차 운동량을 다시 합친 최대 상대오차는 2.24e−14였다. 기존 `--range` 72조건, 전곡 길이의 새 구간 24조건, 머리가 없는 새 구간 24조건을 각각 비교했다. 두 버전과 세 속도에서 실제 각 사건의 구간, 횟수·순번 필드도 확인했다. 이미 지정된 7개 구절에서는 별도의 게임 이벤트 시계로 행 번호, 각 타건시각, 축 레인 전체의 누적 타수, 화음의 실제 공통 레인과 인계 묶음의 반복 레인을 확인했다. 원래 시계와 대조한 398건은 긴 축 259개·화음 94개·짧은 인계 45개였다. 그중 구간 시작 전에 출발한 건수는 각각 21개·1개·2개였다. 차분별 원장은 비공개 결과 경로에 보관한다.

## 재현과 기존 동결본

신규 실행을 계산용 별도 경로에 둔다. 이전 입력표나 동결 실행 파일 경로를 출력으로 지정하지 않는다.

```sh
src=v53/tabletransfer/radarlearn/jackroles
ctx="$PRIVATE/jackroles-sections-20261204/context"
mkdir -p "$ctx"
c++ -std=c++17 -O3 -I"$OPENLR2_S/LR2/chart_radar" -I"$OPENLR2_S/dep/sqlite" "$src/extract.cpp" -l:libsqlite3.so.0 -o "$ctx/extract"
c++ -std=c++17 -O3 -I"$OPENLR2_S/LR2/chart_radar" -I"$OPENLR2_S/dep/sqlite" "$src/context/check.cpp" -l:libsqlite3.so.0 -o "$ctx/check"
"$ctx/extract" --context-range 10 20 1.0 "$chart"
"$ctx/extract" --events-range 10 20 1.0 "$chart"
```

초기 v1과 동결 v2의 헤더·실행 파일·입력표 지문은 그대로 보존했다. 새 실행 파일은 기능이 추가되어 바이너리 지문이 다르다. 새 실행으로 `--batch`와 `--v1 --batch`를 각각 7,188개 원본에 다시 적용해 원속·98%·102% 표 6개의 바이트 단위 SHA256이 동결본과 같음을 확인한다. 전체 표의 SHA와 신규 검산 결과는 비공개 `$ctx/summary.json`에 있다.

기존 선발 영수증에는 `roles.hpp`, `extract.cpp`, `extract.py` 자체의 지문도 포함돼 있다. 이 영수증을 확인할 때에는 커밋 `6ddf75254758bb416256341f51b1fde574f36187`에서 사용한 소스를 읽는다. 최초 v1 소스는 그 커밋의 v2에 앞서서 비공개 `jackroles-20261204/v1/source`에 보존했다. 같은 환경에서 아래 명령으로 두 구버전 실행 파일을 새 디렉터리에 재구성했다.

```sh
mkdir -p "$ctx/legacy-source"
git archive 6ddf75254758bb416256341f51b1fde574f36187 "$src" v53/tabletransfer/radarlearn/jackruns v53/identifiability/events/events.hpp | tar -x -C "$ctx/legacy-source"
frozen="$ctx/legacy-source/$src"
c++ -std=c++17 -O3 -I"$OPENLR2_S/LR2/chart_radar" -I"$OPENLR2_S/dep/sqlite" "$frozen/extract.cpp" -l:libsqlite3.so.0 -o "$ctx/legacy-v2"
c++ -std=c++17 -O3 -I"$frozen" -I"$OPENLR2_S/LR2/chart_radar" -I"$OPENLR2_S/dep/sqlite" "$PRIVATE/jackroles-20261204/v1/source/extract.cpp" -l:libsqlite3.so.0 -o "$ctx/legacy-v1"
python -BS "$src/context/verify.py" "$PRIVATE" "$ctx"
```

이 도구와 컴파일러를 재현하지 않고 원래 보존한 바이너리로 검산할 때는 v1 SHA256 `8018c75453ed0d89aa44fc3c2b49f60a216af087cad9fc40dc44b3bd421195d2`, v2 `9fe31f07c2b301fa063753805c89ae36369228e40b520fce1f8b4b23d3082af4`와 각각 일치하는지 확인한다. 구간 문맥과 원장 모드는 신규 실행 파일에서 제공한다.

[공개 검산 집계 및 버전별 지문](summary.json)에 7,188차분·두 버전·세 속도의 입력표 여섯 개가 있다. 일곱 실구절에서 원래 건반행 및 시각과 대조한 사건은 총 398개이며, 그중 구간 전에 시작한 사건은 긴 축 21창·반복 화음 1회·짧은 인계 2회였다.
