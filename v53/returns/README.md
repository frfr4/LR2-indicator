# v53O · JACK과 CHORD 분리

[Windows x64 ZIP](../builds/OpenLR2_v53O_Windows_x64_candidate.zip) · [DX11 선곡 화면 18장](render/README.md) · [설치와 인수인계](인수인계.TXT) · [사용자 판정](results/review.tsv) · [선곡 18개](results/screens.tsv) · [단독 JACK 47개](results/specialists.tsv) · [주축이 바뀐 90개](results/winners.tsv) · [큰 변화](results/large-changes.tsv) · [가속 대조](results/speed.tsv)

N에서 두 손가락을 함께 반복한 경우와 한 손가락만 남긴 채 옆 손가락을 교체한 경우의 CHORD가 같았다. 동작 6축 중 JACK이 1위였다가 CHORD가 앞선 차분이 M→N에서 53개였다. O에서는 이 중 34개가 JACK으로 돌아왔고 19개는 CHORD를 유지한다. [바뀐 두 집단](results/flips-m-n.tsv)을 정답으로 두지 않았다.

## 어떤 동작을 구분했나

- JACK은 한 키를 다시 누르고 정지하는 부담과 연속 재타를 본다. 앞뒤 입력과 분리된 짧은 두 타건은 같은 손에 남는 손가락과 움직이는 손가락을 구분한다. 중앙 키를 양손에 배정한 경우를 모두 고려한다. 여러 손가락의 연타가 동시에 끝날 때는 각 손가락의 부담을 제곱한 뒤 더한다. 예전 합산 과정에서 생기던 손가락 사이의 교차항을 제거했다.
- CHORD는 함께 되돌아온 손가락 수, 빠져나가거나 새로 들어간 손가락 수, 같은 손가락이 연속해서 남는지와 그 역할이 옆 손가락으로 바뀌는지를 구분한다. 0.38초, 2.8초, 17초의 회복을 따로 추적한다. 반복 경로가 켜지는 좁은 속도 구간에서 점수가 급등하던 현상을 줄였다.
- 짧게 벌어진 화음은 직전 8개 간격 중 두 번째로 긴 간격을 기준으로 본다. 다음 간격은 기준의 18% 이내, 첫 타부터의 폭은 42% 이내여야 한다. **같은 키가 다시 나오면 새 타건으로 분리한다.** 묶일 수 있는 간격의 길이에 따라 실제 시각과 화음 해석을 함께 쓴다. 두 해석의 비중은 차분 단위로 정하므로 서로 다른 분산 패턴이 섞인 경우 추가 검토가 필요하다.
- 강도 추정은 각 동작의 부하와 N의 강도 추정의 기하평균을 쓴다. 다른 구간의 건반 전체 압력이 두 축을 과도하게 끌어올리는 영향을 줄였다. 계수는 시험값이다. 곡별 예외나 점수 상하한을 넣지 않았다. 다른 축의 점수로 JACK과 CHORD를 깎지 않는다.

[contact.hpp](contact.hpp)에서 두 축만 다시 계산한다. 6,238개 행의 순서, 나머지 여섯 축과 램프 열, 3,403개 잠정행을 보존했다. 실제 타건 시각을 재생한 2,835개 중 90개에서 동작 주축이 바뀌었다. 장비를 특정할 수 없는 기록은 기존 키보드 및 비트콘 운지 관측을 함께 쓴다. 기기별 실플레이는 별도다.

## 같은 속도에서 무엇이 달라졌나

초당 10행, 288행이다. 아래 네 가지 2키 패턴은 노트 수와 타건 시각이 같다. [10가지 패턴과 8가지 속도](results/contacts.tsv)를 실제 BMS 디코더에 넣었다. 80개 모두 다른 여섯 축은 N과 같았다.

| 두 키를 누르는 방법 | N JACK | O JACK | N CHORD | O CHORD |
|---|---:|---:|---:|---:|
| 12를 그대로 반복 | 0.00 | 0.00 | 566.65 | 403.53 |
| 12 → 13 → 23 순환 | 141.79 | 146.35 | 566.65 | 358.47 |
| 12 → 13 → 12 → 14 순환 | 140.68 | 148.61 | 566.65 | 311.27 |
| 12 → 34 → 56 순환 | 0.00 | 0.00 | 0.00 | 0.00 |

12는 1번과 2번 키를 동시에 누른다는 뜻이다. 동일한 패턴을 가속한 [기존 35개 검사](results/acceleration.tsv), [20개 합성 대조](results/controls.tsv), [다른 구간 덧붙이기 90쌍](results/phrases.tsv)도 통과했다. 이 숫자들은 동작을 분리했는지 보기 위한 대조값이다.

## 판정과 차이가 나는 곳

동작 주축은 NOTES, TECH, DELAY, JACK, CHORD, SCRATCH의 1위다. 강축은 그 최고점의 80% 이상이다. [분류별 표본](results/panels.tsv)의 집단은 중복되므로 합산하지 않는다. 이미 후보를 비교하면서 확인한 자료이므로 새로운 독립 평가로 해석할 수 없다.

| 검증 집단 | N | O |
|---|---:|---:|
| 사용자 단독 JACK 주축 | 10/10 | 10/10 |
| 사용자 단독 CHORD 주축 | 15/15 | 15/15 |
| 사용자 지정 주축 전체 | 97/97 | 97/97 |
| 지정한 복합주축 전부 강축 | 12/13 | 12/13 |
| 단독 JACK 전문표에서 JACK 1위 | 21/47 | 26/47 |
| 같은 47개에서 JACK 2위 이내 | 33/47 | 41/47 |
| 다른 곡군의 단독 전문표 전체에서 1위 일치 | 290/363 | 295/363 |
| 시각이 있는 腕ガチ에서 JACK 또는 CHORD 1위 | 386/397 | 384/397 |

단독 JACK에서 새로 1위가 된 5개는 Faurie, Melotte 333, complement와 ラスティゲート 두 차분이다. 단독 전문표 363개에 CHORD 단독 사례가 없다. 전체 시각 자료에서 CHORD 표기 8개는 두 버전 모두 CHORD 1위다. 腕ガチ는 JACK과 CHORD를 구분하지 않는다. 明日をけっとばせ！ 한 차분은 TECH가 앞서고 Drop! [EX]는 DELAY 814.97, JACK 814.45로 순서가 바뀌었다.

- 묵염 HYPER는 JACK 2796.85→2214.73, CHORD 2519.38→2602.75다. 8축 1위 STAMINA 3311.90은 그대로다. U9의 CHORD 1014.93→637.98은 재검토 대상으로 남겼다.
- gorillante의 CHORD 우세 폭은 4.46→15.62점, kyrka의 JACK 우세 폭은 11.61→12.68점이다. End Time -Extra-에서 공동주축인 CHORD가 여전히 약하다. unhappy century에서는 JACK 752.20이 NOTES 740.94와 CHORD 734.28을 앞선다.
- 98%·원속·102%에서 JACK의 최대 하락은 34.55→1.43점, CHORD는 4.71→1.10점이다. [남은 역전](results/reversals.tsv)은 각각 13개와 2개다. 롱노트 끝 시각이 없어 가속 비교는 건반 5축에 한정했다. 원속에서 반전과 스크래치 제거는 각각 2,835개를 대조했다.
- 기존 실제 플레이어의 [HARD 대조 5쌍](results/player-pairs.tsv)에서 같은 사람이 한쪽만 클리어한 횟수 차이와 8축 최고점 차이의 방향은 N과 O 모두 4쌍에서 일치한다. 이 자료는 전체 난도 순서에 대한 보조 근거다. 축별 정답을 제공하지 않는다.

## 눈금과 남은 오차

[고표본 비교](results/comparison.tsv)와 [전체 요약](results/summary.json)은 공개 Walkure HARD와 8축 중 최고점을 기존 눈금으로 대조했다. 예상 EASY/HARD 수치에는 손대지 않았다. 공개 HARD가 있는 1,236개는 전부 타건 시각이 있다. 1~5점대 110개에서 동작 6축과 전체 8축의 1위가 모두 유지됐다. 양끝은 기존 눈금을 연장한 비교다.

| 공개 HARD 구간 | 수 | N 중앙절대오차 | O 중앙절대오차 |
|---|---:|---:|---:|
| 1~5점대 | 110 | 27.64 | 27.64 |
| 6~14점대 | 431 | 39.10 | 39.10 |
| 15~23점대 | 459 | 29.74 | 29.43 |
| 24점대 | 99 | 29.15 | 30.56 |
| 25점대 | 82 | 38.52 | 42.81 |
| 26점대 | 38 | 62.66 | 66.04 |
| 27 이상 | 17 | 130.20 | 128.65 |

1천 명 이상 주 비교군 1,090개의 중앙절대오차는 32.505→32.801점이다. 100점 초과는 107→104개다. 특히 G e n g a o z o _ F U C에서 JACK이 1245.56→1318.45점으로 올라 과대 추정 가능성이 커졌다. 이 사례는 강도와 복합 판정을 나눠서 확인한다.

## 재현 방법

저장소 루트에서 Python 3.11 이상으로 다음 두 검사를 실행한다. ZIP 검사는 배포 파일을 포함한 체크아웃에서 실행한다.

```sh
python v53/returns/archive_check.py
python v53/builds/verify_o.py
```

네이티브 재생은 [Windows 빌드 순서](../../.github/workflows/OpenLR2-radar-v53o.yml)를 이용해 OpenLR2에 N까지 설치한 다음 진행한다. 아래 예시는 C++17, SQLite 개발 파일과 NumPy, SciPy가 설치된 Linux에서 쓴다. OPENLR2에 게임 소스의 절대 경로를 지정한다. 아래 설치 명령은 N에서 한 번만 실행한다. 검증을 위한 중간 파일은 별도 작업 디렉터리에 둔다.

```sh
set -eu
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
T="$PWD/v53/returns"
H="$OPENLR2/LR2/chart_radar"
W=$(mktemp -d)
build() { c++ -std=c++17 -O2 -I"$H" "$@" -lsqlite3; }
build v53/independent/ablate.cpp -DDIRECT_ONLY -o "$W/direct_n"
build v52/replay_one.cpp -o "$W/game_n"
build v53/open/validate_n.cpp -o "$W/native_n"
python "$T/install_o.py" "$OPENLR2"
build v53/independent/ablate.cpp -DDIRECT_ONLY -o "$W/direct_o"
build v52/replay_one.cpp -o "$W/game_o"
for f in validate_o isolation clock_check catalog_check; do
    build "$T/$f.cpp" -o "$W/$f"
done
"$W/isolation"
"$W/clock_check"
python "$T/baseline_o.py"
python "$T/replay_o.py" "$W/native_n" "$W/n.npz"
python "$T/replay_o.py" "$W/validate_o" "$W/o.npz"
python "$T/report_o.py" "$W/o.npz"
python "$T/speed_o.py" "$W/n.npz" "$W/o.npz"
python "$T/audit_o.py"
python "$T/check_o.py" "$W/direct_o"
python "$T/contrasts.py" "$W/direct_n" "$W/direct_o"
gzip -dc "$T/results/charts-v53o.tsv.gz" > "$W/charts-v53o.tsv"
"$W/catalog_check" "$W"
python "$T/check_game.py" "$W/game_o" "$W/game_n"
python "$T/archive_check.py"
```

저장 시각 재생은 원본 BMS 2,835개를 게임에서 새로 디코딩하는 과정과 구별한다. 게임에서 직접 불러온 것은 기존 v44의 축약 대조 6개다. 빈 캐시, 확정 표, 0으로 바꾼 잠정행 각각에서 재시작과 밀도·램프 보존을 검증했다. 전체 기록은 [작업일지](../../WORKLOG.md)와 [빌드 인수인계](../builds/인수인계.TXT)에 이어 쓴다.
