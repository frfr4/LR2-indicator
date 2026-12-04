# 히다마리아와 Stella 상위 구간의 공개 난도 대조

2026-12-04 KST 조회. **히다마리아의 Overjoy 6과 현행 Stella 11은 같은 차분**이다. 원제는 `日溜りの街－あ！－ (BMS MASTER)`, 작곡 표기는 猫蟹丸, 차분 제작자는 black train, MD5는 `5c02488ed7f347cf9b78398fa8982e69`다. 2026-05-31 보관된 기존 Overjoy에서 ★★6, 제3기 표에서도 ★★6, 현행 Stella에서 st11로 같은 MD5를 확인했다. HELL과 GOD는 같은 곡의 다른 차분이며 각각 ★★4/5, MD5는 `6b607db3717c41e13d778c83692ba66d`와 `d900e30bdfadb80b32cf6dd1b2754bc2`다. Stella st7의 `日溜りのディレイ－？あ！？－`도 MD5가 다른 qtp13 차분이다. [기존 Overjoy 보관본](https://lr2db.congenial-spirits.com/table/overjoy) · [제3기 Overjoy 원표](https://rattoto10.jounin.jp/table_overjoy.html) · [Stella 원표](https://stellabms.xyz/st/score.json)

| 동일 MD5의 출처 | EASY | HARD | 수치의 분모·성격 |
|---|---:|---:|---|
| Walkure Offline 현 고정 배포판 | **26.13** | **27.21** | `clearDifficultyStarRatings`. 산정에 사용한 차분별 사람 수·구간은 공개 파일에 없음 |
| OpenLR2 v53S, 원본 BMS를 직접 읽은 C++ | **26.22** | **27.26** | 반올림 전 26.2212750852 / 27.2616562008 |
| Walkure 작성자의 2020년 5개 표 결합 시험판 | 있음 | 있음 | 별 척도의 당시 공개값. MD5가 담긴 LR2IR 링크로 확인 |
| Komasan 2026년 5월 수집분 | 불확실 표시 | 불확실 표시 | 233명. 원제·복수 등급 고유 일치. 저자가 두 게이지 모두 불확실로 표시 |
| 구 Stella 추정표 2025년 1월판 | 있음 | 있음 | Stella 자체 단위. 32명 중 EASY 기준 10명, HARD 기준 3명 |

Walkure 고정 파일 SHA-256은 `d351121265bb0f726811b85f6c0054cc9199f15de625436648a61a95f943fbb7`이며, 조회 당시 배포자 저장소 main과 S의 보관본이 일치했다. S의 표시 오차는 각각 +0.09/+0.05이고 두 램프 모두 25~28 구간의 엄격 기준을 충족했다. 실제 3,486타, TOTAL 585, 계산기 HARD POOR 피해 10이다. 이 차분은 S의 기존 개발군에 들어 있었다. 이번 학습에서는 원곡군 연결이 불확실해 제외했다. [Walkure 고정 데이터](https://github.com/naktazdim/walkure-offline/blob/3836d501cd05da8fd8fd4fdc1881b3115399c55b/assets/data/recommendation-model-entries.json) · [S의 공개 계산 자료](../fingering/results/layout_summary.tsv.gz)

프로젝트의 별도 BEST 표본에는 서로 다른 500명의 기록이 있었다. EASY 이상 40명, HARD 이상 13명이다. 관측 성공률에는 이미 이 곡을 선택해 플레이한 사람들의 지력 분포가 반영된다. 이 500명을 원 Walkure 별값 산정의 표본 수로 간주할 근거는 없다. 실제 기록의 개별 배치와 장비는 알 수 없다.

## 정확히 어떤 상위 표본이 있는가

2026-12-04의 현행 Stella에는 st11 38개·st12 21개가 있었다. 아래 표에서 같은 차분이 여러 행에 들어갈 수 있다. Komasan의 개별 화면 행은 제목과 등급이 동시에 일치한 고유 행이다. 다른 수치 행은 MD5로 연결했다.

| 자료 | st11 / 38개 | st12 / 21개 |
|---|---:|---:|
| 현재 Walkure 배포판 EASY·HARD 존재 | 1 | 0 |
| 2020년 Walkure 작성자 시험판 EASY·HARD 존재 | 9 | 1 |
| 구 Stella 자체 척도에서 유효 EASY 추정 | 27 | 9 |
| 구 Stella 자체 척도에서 유효 HARD 추정 | 4 | 1 |
| Komasan 공개 개별 화면 EASY/HARD | 34 | 21 |
| 그중 Komasan 저자가 EASY/HARD 불확실로 표시 | 34 | 21 |
| Komasan 추천용 EASY/HARD MD5 파일 등재 | 0 | 0 |
| 프로젝트 BEST가 있는 차분 | 34 | 21 |
| 그중 EASY 이상 관측이 있는 차분 | 34 | 18 |
| 그중 HARD 이상 관측이 있는 차분 | 8 | 1 |
| 원본 BMS에서 현재 S 별값을 직접 계산 | 38 | 21 |

**2020년 Walkure 원저자의 공개 별 추정표**에는 발광·Overjoy·제2발광·Satellite·Stella의 3,803개 서로 다른 MD5가 있었다. 원저자는 다섯 표를 합쳐 시험 추정했다고 밝혔다. 현 st12와 겹치는 한 차분은 2020년 당시 st11이었다. 당시 시점의 표 등급을 현 등급에 덮어쓰지 않았다. 히다마리아를 제외한 상위 9개는 EASY 27.34~27.46, HARD 28.36~28.40에 몰렸다. 원저자가 두 판 모두 공개한 같은 MD5끼리 비교하면 EASY 1,249개의 판간 절대차 중앙값 0.37, 90백분위 0.93이었다. HARD 1,236개는 0.42, 1.04였다. 이 과거 시험판을 최신 기준의 오차 0.20를 판정하는 독립 정답으로 사용할 수 없다. [원저자의 2020-03-21 공지](https://x.com/nakt_azdim_/status/1241308345690013696) · [원저자의 실제 추정표](https://docs.google.com/spreadsheets/d/1mBHmEuikMSrOsThVsTOmp0DxSuCudXvFpL1EhuXaGfI/edit)

**구 Stella 추정표**의 같은 MD5는 st11 28개·st12 14개였다. `level`이 `NO DATA`인 행의 `org_level`에는 기존 표 등급이 들어 있다. 이런 행을 실측 추정치에서 제외했다. **Komasan** 화면의 대상 상위 차분 플레이 인원은 st11 중앙값 23명(2~233), st12 중앙값 8명(2~53)이었다. 작성자가 저신뢰로 표시한 값은 필터를 통과한 상위 정답 수에 넣지 않았다. [구 Stella 추정표 안내와 갱신일](https://dainihokan.onushi.com/suitei/) · [Stella EASY 표 원자료](https://shakunetsu.web.fc2.com/suitei/st_easy/data.json) · [Komasan의 표본 경고와 추정값](https://komasan.xyz/bms-tool/estimate/) · [Komasan 추천용 EASY 등재 파일](https://komasan.xyz/bms-tool/tables/body/easy.json)

기존 저장 시계와 원본 BMS에서 S를 둘 다 계산할 수 있던 차분은 st11 32개·st12 21개다. 원본 직접 계산과 구 시계 재생의 반올림 전 EASY가 0.01 이상 달라진 것은 각각 0개, HARD는 각각 1개(최대 0.02481)와 0개였다. SCRATCH는 각각 3개/2개에서 0.01 이상 달랐고 최대 차이는 57.25/63.42였다. 히다마리아는 두 계산 경로에서 별 표시가 같았다.

## Freshness Vacation과 Avantgarde

둘 다 현 st11이며 최신 Walkure와 작성자의 2020년 5표 시험판에 해당 MD5의 EASY/HARD 값이 없다. 아래 C++ S 열은 원본을 읽어 계산한 게임 예측이다.

| 차분·MD5 | S EASY/HARD | 구 Stella 자체 척도 | Komasan ★ EASY/HARD | Komasan 표본 | 프로젝트의 별도 BEST |
|---|---|---|---|---|---|
| Freshness Vacation · `599303e3129dedc4d3658b84aa9fc7d7` | 25.36 / 26.82 | 양쪽 모두 수록 행 없음 | 양쪽 불확실 | 2명 | 5명, EASY 이상 5명·HARD 이상 1명 |
| Avantgarde [Oripathy] · `4e8047d3e6fc04366e2b92fcf67cef02` | 25.43 / 27.49 | EASY 표본 4/10, HARD는 `NO DATA`(0/10) | 양쪽 불확실 | 10명 | 34명, EASY 이상 18명·HARD 이상 0명 |

두 행 모두 Komasan에 표본 불확실 표시 1·EASY 경고 1·HARD 경고 1이 찍혀 있다. 두 MD5는 Komasan의 필터를 통과한 EASY/HARD 추천용 공개 파일 양쪽에서 빠져 있다. Komasan 개별 화면은 MD5를 담지 않아 정확한 제목과 st11 등급이 모두 일치하는 행을 사용했다. 같은 제목의 sl0 Freshness Vacation 행은 별도다. 이 자료로 새 게임 예측이 최신 Walkure 정답에서 얼마나 벗어났는지 확인할 수 없다. [현 Stella의 MD5 목록](https://stellabms.xyz/st/score.json) · [구 Stella HARD](https://shakunetsu.web.fc2.com/suitei/st_hard/data.json) · [Komasan 추정과 표본 경고](https://komasan.xyz/bms-tool/estimate/)

## 재현

Git 바깥에 공개 원자료와 출처별 SHA-256, 차분별 59행 대조표를 보존한다. 기존 스냅샷에 `--fetch`를 주면 누락된 파일만 받는다. 출처가 바뀐 시점을 비교하려면 새 디렉터리를 지정한다. `PRIVATE`는 비공개 개발 환경 절대 경로다.

```sh
python v53/tabletransfer/topcheck.py "$PRIVATE/tabletransfer/topcheck" \
  "$PRIVATE/repro/run" "$PRIVATE/tabletransfer/topcheck/report-final" \
  --direct "$PRIVATE/tabletransfer/native.tsv" --fetch
```

이 대조의 59행 파일은 비공개 검증 위치에 저장한다. 후보 적합에 전달하지 않았다.

### 원저자의 2020년 CSV 복원

위 명령의 `--fetch`는 저자의 공개 스프레드시트에서 다섯 시트를 각각 CSV로 받는다. `walkure2020-insane.csv`는 発狂BMS難易度表, `walkure2020-overjoy.csv`는 Overjoy, `walkure2020-second.csv`는 第2発狂難易度表, `walkure2020-satellite.csv`와 `walkure2020-stella.csv`는 Satellite·Stella다. 개별 시트를 직접 복원할 때는 `SHEET/gviz/tq`에 `tqx=out:csv`와 URL 인코딩한 시트 이름을 전달한다. 스프레드시트 ID는 `1mBHmEuikMSrOsThVsTOmp0DxSuCudXvFpL1EhuXaGfI`이다. 전 시트를 담은 원본 파일도 별도로 내려받을 수 있다. 출력 `report-final/summary.json`에 각 CSV의 출처 URL 및 SHA-256이 기록된다. [Stella 시트 CSV](https://docs.google.com/spreadsheets/d/1mBHmEuikMSrOsThVsTOmp0DxSuCudXvFpL1EhuXaGfI/gviz/tq?tqx=out%3Acsv&sheet=Stella) · [전체 XLSX](https://docs.google.com/spreadsheets/d/1mBHmEuikMSrOsThVsTOmp0DxSuCudXvFpL1EhuXaGfI/export?format=xlsx)
