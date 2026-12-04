# 원본 BMS에서 v53S 계산

각 MD5의 BMS를 S 선곡 계산기와 같은 시드로 읽고, `v44::measure` 결과에서 `player_s::estimate`와 `v44::scores`를 실제로 실행한다. EASY/HARD는 표시 전 실수값이다. 8축은 S 계산기가 반환하는 소수 둘째 자리 값이다. 같은 차분이 여러 표에 있어도 한 행으로 계산한다. 원본·전체 산출표·체크포인트는 비공개 작업 폴더에 저장한다. [최종 원본·표 대조](inventory.json)

| 비공개 native.tsv 열 | 의미와 사용 범위 |
| --- | --- |
| `md5` | 원본 바이트의 MD5. 네이티브 계산 후 같은 파일의 SHA-256을 다시 검사한다. |
| `s_easy`, `s_hard` | 현재 제품 S의 예상 난이도. 이전 개발 자료로 학습한 기준이다. 새 곡군 분할의 순수 동작 입력은 `motion_` 접두사의 열이다. |
| `axis_*` 8열 | 표시 순서 NOTES, TECH, DELAY, JACK, CHORD, STAMINA, SCRATCH, SOF-LAN. 이미 맞춘 환산 계수를 포함한다. |
| `gauge_*` 7열 | 유효 TOTAL, 기본 TOTAL, EASY 노트당 회복, HARD 실제 POOR 피해·연속 허용 POOR 수, 판정 랭크, EASY 표시 가용성. 정상 추정치도 음수가 될 수 있어 EASY 결측은 마지막 열로 식별한다. HARD의 실제 게이지 가격은 해당 POOR 규칙을 사용한다. |
| `motion_*` 227열 | 총 판정 노트·길이, 건반/스크래치 LN 개수와 점유 합계 초·유지 중 건반 입력, 스크래치 병행, 교대 무재타 화음, S의 6배치×2장비 운지 비용 및 동작 순서. 배치별 기여를 차분 내에서 집계한다. 게이지를 쓰는 종반 동작 집계는 노트 수에서 나온 기본 TOTAL을 사용한다. |

동작 열은 S의 적합된 EASY/HARD 또는 레이더 값을 참조하지 않는다. 키보드·비트콘별 열의 `mean/fourth/eighth/peak/ending/suffix`는 기존 `hands_s.hpp`의 시간 집계다. 여섯 배치에서 평균을 내며 effort와 endurance에는 최댓값−최솟값도 남긴다. `motion_sequence_*`는 실제 타건 순서를 사용한다. 합성 채보에서 TOTAL 7종을 바꿔 227열이 전부 같은지, 실제 POOR 피해가 같은 11쌍에서 S HARD도 같은지 검사했다. LN 끝만 움직인 합성에서는 노트 수가 같아도 추출한 유지시간이 달라졌다.

## 전수 결과

네 표에서 중복을 제거한 6,350개와 구 2,835개 중 2,765개가 겹쳤다. 합집합 6,420개에서 원본 바이트 MD5·체크포인트 SHA-256을 검산했고, 공개표가 SHA-256을 제공한 5,031개는 그 값과도 일치했다. Satellite 2,584개, Stella 2,447개, 발광 1,035개, Overjoy 413개를 전수 계산했다. 파싱 실패와 수치 오류는 0개다. 원본 헤더에서 `#PLAYER`가 1 이외인 35개(0이 1개, 2가 23개, 3이 11개)가 있었다. 6,420개 모두 1P 6/7건반 사용이 확인되었고 2P 가시 노트·LN 사용은 0개였다. 헤더와 실제 채널을 구분해 집계했다.

최종 비공개 `native.tsv` SHA-256은 `0f3c512166e7b4f457c8b049a2d7ec3986282fdd907c17190ce03fa88494391d`이다. 완료한 체크포인트에서 다시 실행해 같은 SHA-256을 확인했다. Stella 11급 38/38, 12급 21/21을 실제로 계산했다. EASY 25.5 이하는 각각 2/38(5.26%)와 0/21, HARD는 각 0개였다. 이 비율은 고정 S의 출력 분포다.

## 기존 재생 결과와의 차이

구 2,835개 모두 같은 MD5에서 종전 `native_s.tsv`와 비교했다. EASY 표시 가용성은 전건 일치했다. 실제 BMS C++ 기준으로 EASY/HARD 표시가 달라진 차분은 134/144개, 표시 전 평균 절대차는 0.00170249/0.00210079, 최대 절대차는 0.50472982/0.90809698이다. 이 수치는 두 C++ 계산 경로 간의 차이다. 일곱 레이더 축은 전건 같았고 SCRATCH는 200개에서 달랐다. SCRATCH 최대차는 118.06이다. [전수 비교](parity.json)

EASY/HARD 중 하나라도 0.01 이상 달라진 132개는 모두 스크래치 LN을 가진 차분이었다. S의 `cadence::live`는 스크래치 LN 동안 건반이 얼마나 겹치는지 실제 끝 시각을 읽어 `holdRate`에 넣는다. 기존 `clocks`에는 LN 끝이 없고 `v53/tempo/curve.cpp`는 `Motion.signal`만 읽는다. 실제 노트, 게이지, 운지, 동작 순서와 모든 계수를 고정하고 오직 이 `holdRate`만 0으로 돌리면 132개에서 구 EASY/HARD와의 최대차가 각각 0.00000275/0.00000346 이하였다.

SCRATCH가 달라진 200개까지 포함한 합집합에서는 195개에 스크래치 LN이 있었다. 같은 대조 후 SCRATCH 최대 잔차는 0.01, 평균은 0.00025다. 나머지 다섯 개는 스크래치 LN이 없고 축 차이도 0.01뿐이었다. 이 수준에는 재생 시각의 정밀도 및 반올림 영향이 남을 수 있다. 층별 C++ 대조는 입력군을 순서대로 구 자료로 바꿔 마지막 출력이 구 재생과 일치하는지 검사한다. [입력군별 원시 점수 대조](layers.json)

구 학습의 성적은 구 입력으로 재현한다. 새 전이 연구에서 실제 게임 기준이 필요하면 이번 직접 계산 표를 사용한다. 원본별 예측이 과거 학습에 사용된 원곡군과 겹칠 때에는 훈련·평가용 독립 기준으로 해석할 수 없다. 상위 st11의 두 낮은 S 예상값은 별도로 동일 수식을 분해했다. [상위 차분 비교](upper.md)

## 재현과 재개

체크포인트 키는 C++ 바이너리와 Python 추출 실행기 두 소스 버전의 SHA-256이다. SQLite에 파일 SHA, 완료 행 및 오류를 차분별로 저장하고 소비자용 TSV를 원자 교체한다. 재시작 시 완료된 원본 해시가 바뀌었으면 중단한다. `finish.py`는 4표 MD5와 기존 2,835개 합집합이 준비될 때까지 수집 디렉터리에서 새로 생기는 원본을 처리한다. 수집기가 이미 종료되어 누락 원본을 복원할 수 없는 경우 `run.py`로 확보된 원본만 계산하고 상태 파일의 수와 출처 보고서를 함께 읽는다. 레이더와 모델 소스는 S 설치본을 사용한다.

```sh
SRC=v53/tabletransfer/native
P=/workspace/work/openlr2-private
T="$P/tabletransfer"
W="$T/native-cache"
H=/workspace/work/OpenLR2-S/LR2/chart_radar
mkdir -p -m 700 "$W"
for name in probe layers upper
do
    c++ -O2 -std=c++17 -I"$H" "$SRC/$name.cpp" -o "$W/$name"
done
python -BS "$SRC/finish.py" "$W/probe" "$T" "$P/repro/run/native_s.tsv" "$T/charts" "$P/identifiability-sources/charts" "$P/identifiability-sources/external" --jobs 3
python -BS "$SRC/verify.py" "$W/probe" "$T/native.tsv" "$P/repro/run/native_s.tsv" --require-all
python -BS "$SRC/layers.py" "$W/layers" "$T/native.tsv" "$P/repro/run" "$P/identifiability-sources/charts" "$P/identifiability-sources/external"
python -BS "$SRC/upper.py" "$T" "$W/upper"
python -BS "$SRC/audit.py" "$T" "$P/repro/run/native_s.tsv" "$P/identifiability-sources/charts" "$P/identifiability-sources/external"
```
