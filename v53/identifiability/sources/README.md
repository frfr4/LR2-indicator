# 실제 타건 시각의 출처와 원본 BMS 복구

원본 BMS는 비공개 저장 공간에서 검증한다. 카탈로그 해시 하나가 차분 하나다. 여러 출처에서 같은 바이트를 확인하거나 같은 채보를 12개 장비·배치 조건으로 재생해도 관측 차분 수는 한 개다. 이 조사는 모델 계수를 적합하지 않았다.

## 2,835개 시각을 보관하게 된 경위

| 단계 | 원본을 확인하고 시각을 보관한 차분 | 출처 |
|---|---:|---|
| 초기 원본 재생 | 155 + 2 + 92 = 249 | 복합 패턴 155개, Etterna 대조 예시 2개, 사용자 판정 중 기존 9개와 겹치지 않은 92개를 합쳤다. [조립 코드](../../attribution/data.py) · [92개 수집 기록](../../review/round1.md) |
| K.1 | 249 + 939 = 1,188 | 공개 HARD 4·6·24점대 보강 181개, 고표본 752개, 상단 보강 6개의 MD5를 확인해 원본에서 추출했다. [원본과 추가 시계](../../articulation/timeline_k.py) |
| L | 1,188 + 1,435 + 4 = 2,627 | 별도 1,435개와 사용자 관련 4개를 추가했다. [표본 기록](../../field/README.md) · [추출 코드](../../field/clock_l.py) |
| M | 2,627 + 128 = 2,755 | OJ 또는 예상 HARD 상단에 해당하던 기존 요약행의 원본을 보완했다. [M 기록](../../range/README.md) |
| N 이후 | 2,755 + 80 = 2,835 | 공개 HARD 1~2점대 6개와 기존 SOF-LAN 관측으로 고른 74개를 추가했다. [작업일지](../../../WORKLOG.md) · [시계 조립](../../open/replay_n.py) |

S의 개발 분할은 2,027차분이다. 기존 원곡군 분할에서 제외 예시의 곡군도 빼고 공개 EASY 991개와 HARD 981개를 연결했다. HARD가 있는 981개는 모두 EASY도 있다. 이 991개는 716곡군에 속하며 189곡군에는 레이블이 있는 차분이 두 개 이상 있다. 비공개 입력의 `dev`와 `md`만으로 적합 제외 808개를 다른 디렉터리에 보관하고 그 집단의 정답과 플레이 기록은 읽지 않았다. [S 입력 생성](../../fingering/training.py) · [분할 규칙](../../tempo/fit_gauge.py)

## 실제로 다시 받은 입력

- GitHub Actions의 v52 실측 ZIP 12개는 특징표와 누락 목록을 담고 있다. `v53/risk/results/source-artifacts.json`의 ID와 해시를 확인했다. 실측 워크플로는 별도 Actions 입력 캐시 4+8개를 사용했다. 캐시 목록의 존재는 개별 파일 복구 증거로 세지 않았다. [v52 실측](../../../.github/workflows/OpenLR2-v52-measure.yml) · [v52 ZIP 목록](../../risk/results/source-artifacts.json)
- v53 동작 실측 ZIP 12개는 v52 ZIP과 다른 아티팩트다. 실제 15,135,099바이트를 받고 매 ZIP의 SHA-256을 확인했다. 안쪽 `replay-inputs.zip`의 원본 208개에서 파일 내용의 MD5가 전부 맞았다. 개발 91개와 적합 제외 50개가 현재 2,835개에 속하며 나머지 67개도 그 아카이브에 있다. 반면 v44 시험 BMS 6개는 원본과 같은 이름을 쓴 축약 파일이며 파일 내용의 MD5가 맞는 것은 0개였다. [v53 아티팩트 목록](../../recovery/manifest.json) · [당시 저장 코드](../../motion_batch.py)
- 기존 v50 수집기가 사용한 BMS Score Viewer에서 원래 응답의 Base64를 해독하고 개행을 바꾸지 않은 바이트의 MD5를 대조했다. 991개 공개값 보유 개발 차분 모두 이 경로를 직접 확인했다. [기존 수집기](../../../v50/collect.py) · [현재 복구기](recover.py)
- 당시 보조 출처였던 darksabun Git 저장소를 같은 커밋으로 고정했다. 행사 목록에서 실제 개발 MD5에 연결되는 200KB 이하의 차분 ZIP만 대상으로 75개를 읽고, 개발 76개 원본과 일치한 것을 확인했다. 이 76개는 공개 EASY/HARD 값이 없는 개발 차분이다. [배포 저장소](https://github.com/darksabun/darksabun.github.io/tree/8e7f5e49207ee49326c0d3dc75a246506bffb48e) · [고정 Git 검증](publisher.py)
- 별도로 같은 커밋에 보관된 난이도표 5개의 `url_diff`를 조사했다. 개발 공개값이 있는 해시에 한정해, 예비 조회에서 읽을 수 있었던 배포처 세 곳의 단일 차분 링크와 소형 ZIP을 다시 확인했다. 37개 주소 중 24개(24곡군)가 파일 내용의 MD5와 일치했다. 24개 모두 EASY와 HARD 공개값이 있다. 10개는 미디어 없는 소형 차분 확인을 위한 크기 제한을 넘었고, 2개는 ZIP이 아니었고, 1개는 404였다. 원문 SHA-256, 당시 목록의 URL, 현재 응답 URL, ZIP 내부 이름은 비공개 출처표에 보관한다. [차분별 배포 링크 검사](author_links.py)

적합 제외 808개도 전부 MD5와 출처 SHA-256이 일치했다. v53 원본 아카이브에서 50개를 가져오고 뷰어로 757개를 읽었다. 남은 1개는 뷰어의 HTTP 404를 확인한 뒤, 옛 작업일지의 기록과 같은 배포자가 게시한 36,588바이트 차분 ZIP에서 복구했다. 안에 든 BMS는 5,279,050바이트였으며 카탈로그 MD5와 정확히 일치했다. 최초 추출기의 4MB 단일 파일 한도를 기존 v49의 16MB로 고친 뒤 판독했다. 이렇게 확보한 808개 모두 S의 건반 및 스크래치 포함 시계가 원래 보관한 값과 일치했다. 이 절차에는 MD5·분할·시계만 사용했다. [완성된 원본 명세](results/inventory.json) · [외부 파일 시계 검산](results/external-clocks.json) · [당시 수집 경위](../../../WORKLOG.md)

## 개발 원본 실사 결과

S 선곡 경로와 같은 디코더와 MD5 앞 8자리의 시드로 읽었다. 개발 **2,027/2,027**개에서 건반 시계와 스크래치를 포함한 전체 시계가 각각 보관 자료와 일치했다. 원본과 같은 노트 개수와 유효 TOTAL도 전부 일치했다. 원시 TOTAL이 보관된 유효값과 달랐던 7개에는 게임의 기본 TOTAL 계산이 적용된다. 그중 공개값이 있는 2개는 `#TOTAL 0` 1개와 헤더 생략 1개이며 유효값은 각각 500과 377이다. [개발 전수](results/development.json) · [공개 레이블 보유분](results/rated.json) · [컴파일러·입력 버전](results/versions.json)

| 조건 | 개발 차분 | 개발 원곡군 | 공개 EASY | 공개 HARD |
|---|---:|---:|---:|---:|
| 전체 | 2,027 | 1,396 | 991 | 981 |
| 길이가 있는 건반 또는 스크래치 LN | 468 | 401 | 110 | 108 |
| 건반 LN | 354 | 311 | 77 | 75 |
| 스크래치 입력 | 2,009 | 1,381 | 987 | 977 |
| 스크래치 LN | 234 | 209 | 59 | 59 |
| BPM 변경 | 431 | 300 | 254 | 247 |
| STOP | 69 | 51 | 37 | 34 |

개발 1,396곡군 중 424곡군에 차분이 두 개 이상 있다. 이 숫자는 실제 플레이어 쌍의 장비나 배치가 같다는 의미가 없다. 공개 레이블이 있는 LN 차분 110개는 103곡군이며 그중 두 차분 이상에 LN과 레이블이 모두 있는 곡군은 7개다. 스크래치 LN은 59개 57곡군이다. 양쪽 차분에 EASY 공개값이 있고 같은 원곡 안에서 LN 유무가 다른 경우는 21곡군 31쌍이다. 스크래치 LN 유무만 따지면 14곡군 17쌍이다. 서로 다른 차분은 타건 순서 등도 바뀔 수 있으므로 이 집계만으로 LN 단독 효과를 추정할 수 없다. 출처 겹침은 집계 JSON의 항목별로 보이고, 원본 총수에는 한 번만 센다. 이미 확보한 해시는 다운로드를 재사용하므로 조회 순서에 따라 뷰어에서 다시 받은 개수는 달라질 수 있다.

## 재실행

Linux에서 기존 S 계측 입력, Python 3.12·NumPy 및 C++17 컴파일러를 사용한다. 셸 변수 `REPO`, `PREPARED`, `PRIVATE`, `OPENLR2_S`에 연구 저장소, 복원된 S 입력 디렉터리, 새 비공개 디렉터리, S 적용 트리의 절대경로를 지정한다. `PRIVATE`는 Git 밖에 둔다.

```bash
set -eu
umask 077
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
cd "$REPO/v53/identifiability/sources"
mkdir -p "$PRIVATE"
python recover.py "$PREPARED" "$PRIVATE" --scope rated
python archives.py "$PREPARED" "$PRIVATE"
python publisher.py "$PREPARED" "$PRIVATE"
python author_links.py "$PREPARED" "$PRIVATE"
python recover.py "$PREPARED" "$PRIVATE" --scope development
python recover.py "$PREPARED" "$PRIVATE" --scope heldout
python publisher.py "$PREPARED" "$PRIVATE" --heldout-missing
g++ -O2 -std=c++17 -I "$OPENLR2_S/LR2/chart_radar" census.cpp -o "$PRIVATE/census"
python audit.py "$PREPARED" "$PRIVATE" "$PRIVATE/census" --scope rated
python audit.py "$PREPARED" "$PRIVATE" "$PRIVATE/census" --scope development
python audit.py "$PREPARED" "$PRIVATE" "$PRIVATE/census" --scope external-clocks
python inventory.py "$PREPARED" "$PRIVATE" --require-complete
```

`archives.py`는 비공개 `motion-archives/<artifact-id>.zip`을 먼저 검사한다. GitHub CLI의 임시 다운로드 주소에 접근할 수 없는 환경에서는 연결된 GitHub의 워크플로 아티팩트 다운로드 기능으로 같은 ID를 받아 여기에 놓는다. `recover.py`는 응답과 체크섬을 차분마다 기록하고 재실행 시 일치하는 파일부터 재사용한다. 파일별 SHA-256 목록과 분할은 `inventory.py`로 재검증한다. 전체 공개 목록과 비교한 열람 범위는 고정 아티팩트와 이 조사에 사용한 배포 경로에 한정된다. 차분 해시 일치는 제작자나 실제 플레이어의 장비·운지·일반 탭 해제 시각을 증명하지 않는다.
