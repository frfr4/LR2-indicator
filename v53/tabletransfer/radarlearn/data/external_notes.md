# 7키 운지·기술 재타의 공개 해설 근거

2026-12-04 KST. V1 레이더의 원곡 분할과 약한 라벨을 동결한 뒤, 표 작성자·차분 제작자·실제 플레이어가 어느 차분의 어떤 동작을 지칭했는지 확인했다. 지정 사례 7개는 연구자가 원문을 찾아 고른 예시 평가 전용이다. V1 후보를 적합하거나 선발할 때 추가한 근거는 0건이다. [고정 분할](split.py) · [원문 분류와 검산](external_notes.py) · [집계와 SHA-256](external_notes.json)

| 출처 | 원자료 | 확인한 내용 |
|---|---:|---|
| Khibine BMS同梱譜面難易度表 | 4,000행, 유효한 고유 MD5 3,994개 | 비어 있지 않은 해설은 1,970행. 정해 둔 TECH·운지 표현은 분석 대상에서 0개였다. 차분명·행사 URL·MD5를 잇는 목차로 사용했다. [원표](https://khibine.tobiiro.jp/table.html) |
| 第2通常難易度表 | 4,776행, 유효한 고유 MD5 4,752개 | 해설과 별도로 입력한 태그도 조사했다. 운지 무너뜨리기·운지력 요구 등 강한 근거 2개, 어려운 배치 등의 언급 10개, 구체적 패턴 1개였다. 한 차분에 중복 가능하다. [원표](https://bmsnormal2.syuriken.jp/table.html) |
| Getaji’s BMS Library | 9,003행, 유효한 고유 MD5 8,961개 | 확인한 약한 언급 37개, 패턴 23개. 이전 V1이 이미 이 출처 일부를 사용했다. [원표](https://getaji-bms-library.pages.dev/) · [해설 작성·인용 방침](https://getaji-bms-library.pages.dev/about/) |
| みんな仲良く難易度表 | 419행, 고유 MD5 419개 | 약한 언급 4개. Z 등급은 특이한 채보 전반을 가리키므로 등급만으로 TECH를 부여하지 않았다. [원표 및 Z 설명](https://auno653.github.io/minnanakayoku/) |

각 숫자는 원문의 comment, tag 두 필드에서 추출했다. 제2통상의 note는 숫자로 된 채보 분포이며 제목·장르·제안자·제작자 이름에는 규칙을 적용하지 않는다. 보호된 30곡·과거 판정과 연결된 차분 및 봉인 확인군은 기존 카탈로그와 MD5가 겹치는지만 세고 해당 행의 해설을 파생 파일에 쓰지 않는다. 외부 MD5의 실제 원곡 중복은 별도로 감사했다. [원곡 연결 코드](external_groups.py)

- **strong**은 특정 차분을 직접 테크니컬하다고 평가했거나 운지가 흐트러지는 동작·운지력 요구를 명시한 경우다. **mention**은 ‘누르기 어렵다’, ‘특이한 배치’ 등 설명이 짧은 경우다. **pattern**은 복합 재타, 빠진 음이 있는 교대·데님, 오른손 데님처럼 동작이 특정된 경우다. 어느 값도 전체곡 TECH 최고축 정답을 뜻하지 않는다.
- 알려진 6,420개 밖에 75개 차분에서 선별어를 찾았다. 강한 근거 6개, 언급 50개, 패턴 21개이며 한 차분에 여러 종류가 공존한다. 기존 개발·선발 안에는 총 5차분, 강한 근거 0개였다. 변박·리듬난·단순 계단·연타·가치오시만 보이면 TECH 판정을 생성하지 않았다. 이 사전은 관측된 일본어 일부만 포괄하므로 미일치는 음성 정답으로 쓸 수 없다.
- **실물 지정 7개**는 조회한 원본 MD5가 모두 원표와 같았다. 각 원본에 실제 1P 건반 7개 전부의 입력이 있었고 2P 연주 입력은 없었다. 기존 6,420개와 같은 MD5는 0개였다. 7원곡군 중 2개는 기존 보호 곡군, 1개는 기존 선발 곡군과 연결됐다. 나머지 4개는 제목·작곡가·키음 감사에서 과거 원곡 연결이 발견되지 않았다. 모두 소급 선발에 사용하지 않는다. 독립 무작위 표본의 적중률을 이 사례들로 계산할 수 없다.

## 차분을 명시한 실제 플레이 후기

| 차분 | 후기에서 확인한 범위 | 원본 대조 |
|---|---|---|
| Seventeen++ [7keys ANOTHER] | 플레이어가 함께 연주한 LN EXTRA와 ANOTHER **양쪽**의 재타 리듬을 테크니컬하다고 설명했다. | 이 ANOTHER는 기존 원곡 연결이 발견되지 않았다. 125ms 이내 같은 레인 재입력 91회. 바로 이웃한 타건행의 겹침 51회 중 그립이 달라지는 화음→화음 30회. [BOFXV 후기](https://manbow.nothing.sh/event/event.cgi?action=More_def&event=127&num=324) |
| techいも [7K ANOTHER] | 한 후기는 SPH·SPA·SPI의 기술적 짧은 재타를 명시했다. 다른 후기는 A에서 두 번 치기와 복합 리듬이 결합한다고 썼다. 61마디 이후 비대칭 양손 분담이라는 표현은 H 전용으로 구분했다. | 이 ANOTHER의 125ms 이내 같은 레인 재입력 202회. 이웃한 행의 겹침 166회 중 그립이 달라지는 화음→화음 33회였다. 기존 보호 곡군과 연결된다. [BOF:ET 후기](https://manbow.nothing.sh/event/event.cgi?action=More_def&event=140&num=343) |
| F0 CHA0S [INSANE] | 게이지별 플레이 결과를 밝힌 사람이 INSANE을 기술적이라고 평가하고 빠른 트릴·재타·연속 스크래치·이중 계단을 함께 들었다. | 기존 원곡 연결이 발견되지 않았다. 여러 동작의 복합 근거다. [A-1 후기](https://manbow.nothing.sh/event/event.cgi?action=More_def&event=144&num=46) |
| Stellar Flare [7key ANOTHER] | 7key ANOTHER에서 기술적인 배치가 증가했다는 감상이다. 같은 글에서 HYPER의 트릴·계단과 INSANE의 연속 스크래치는 별도로 설명했다. | 기존 원곡 연결이 발견되지 않았다. [A-1 후기](https://manbow.nothing.sh/event/event.cgi?action=More_def&event=144&num=41) |

125ms는 이전 구간 검사와 대조하기 위한 집계값이다. 이 값으로 실제 운지나 기술 부담의 우세 축을 정하지 않는다. 원래 게임 시계를 사용하는 [재입력 측정 코드](../../blind30/repeat_types.py)로 재현할 수 있다.

## 재현

기존 연구의 비공개 원자료를 복원한 뒤 다음 명령을 사용한다. 수집기는 이미 보존된 원문을 다시 받을 필요가 없다. 사이트가 바뀐 경우 공개 집계에 기록된 각 SHA-256이 같은지 먼저 확인한다.

```sh
umask 077
R=v53/tabletransfer/radarlearn/data
D="$PRIVATE/radarlearn-20261204/data"
python -B "$R/external_notes_fetch.py" "$PRIVATE"
python -B -S "$R/external_notes.py" "$PRIVATE" "$D/external-notes/report.json"
cmp "$R/external_notes.json" "$D/external-notes/report.json"
```

분류기 입력은 원문 스냅샷과 V1 분할표이며, 별도로 고정한 원곡 묶음 external/charts.tsv도 사용한다. 세부 근거·원문·BMS 해시별 행은 비공개 폴더의 external-notes/evidence.tsv와 panel-provenance.tsv에 둔다. 원본과 개인별 판정을 Git에 싣지 않는다.
