# v53C 손동작 분류와 실수 비용

게임은 7키에서 같은 타수라도 새 건반으로 분산한 입력, 동일 건반 재사용, 앵커를 유지한 그립 변화, 분리 타이밍, 스크래치와 건반의 동시 요구를 구별한다. 게임 옆의 Measure-HandRisk.ps1은 원본 BMS에서 운지와 게이지 경로를 직접 검사한다. 실행 방법·열 정의는 인수인계.TXT에 있다.

| 자료 | 대상 |
| --- | --- |
| results/high-support-outliers.tsv | 익명 실플레이어 1,000명 이상이며 3~26의 기존 지력별 레이더 중앙곡선에서 100점 넘게 벗어난 전 사례 |
| results/audit-6238.tsv.gz | 공식 EASY/HARD, 선수 수·시도 수, OJ 분류, 8축 최고점, TOTAL·회복 노트 전수 |
| results/hand-layouts.tsv.gz | 직접 확인한 325차분의 운지·장비 8가지 별 게이지 경로 |
| results/hand-impact.tsv.gz, hand-gauge-validation.json | 장비별 두 손배치·스크래치 손 위치에 따른 범위, 훈련 곡군과 분리한 공식 난도 검증 |
| results/pattern-validation.json | 약한 전문표 양성의 전수/개발 곡군 교차검사/이전에 열어 본 홀드아웃, 단일축과 복합축 |
| results/pattern-by-reference-skill.tsv | 1천 명 이상 채보의 공식 EASY/HARD 3점대~26점대별 양성 등록 수·상위 1/2축 적중·HARD 최고점 잔차. 각 행은 해당 정수 이상 다음 정수 미만이다. 본문 주 집계는 3.00~26.00이며 이 표는 26.xx까지 따로 확인한다. |
| results/game-controls.tsv, hand-controls.tsv | 같은 입력을 분산·재타·변화 그립·시간차로 바꾼 합성 채보의 게임 8축 및 고정 손배치 실수 시뮬레이션 |
| results/matched-players.tsv.gz, matched-players.json | 손부담 및 판정 폭이 유사한 두 채보 모두를 플레이한 사람들의 실제 EASY/HARD 달성률과 실수 비용 |
| results/calibration.json | 절대 눈금 및 램프의 추가 보정 실험. 손/게이지/결합 및 기존 모델을 동일한 분할로 비교 |
| results/charts-v53.tsv.gz | Windows C에 포함하는 6,238개 내장표. 원본 경로와 동일한 C++ 함수를 실행해 생성 |
| results/catalog-check.json | 내장표와 Python 실험식, MD5 검증 원본에서의 직접 계산·SQLite 재개 결과 |

원본 선수 데이터와 Walkure 고정판의 체크섬 및 출처는 v53/research/README.md, 공개 랭킹 소스는 v48/rebuild.py에 있다. 익명 기록은 차분당 한 선수가 한 번만 등장하는지 확인했다. 공식 HARD가 없는 차분은 결측 처리한다. OJ5 최상위는 공식 HARD가 있는 OJ5의 상위 10%로 근사하고 OJ6·7은 별도 표시한다. 차분 선택 확률, 손배치, 장비 및 시도별 미스 위치는 이 기록에서 관측되지 않는다.

## 재현 순서

저장소 루트에서 실행한다. OpenBLAS와 OMP 스레드를 1로 두어 같은 수치 연산 조건을 사용한다. 분석에 필요한 집계 결과는 results에 동봉했다. 기존 365열을 다시 생성할 필요가 없다.

```sh
python v53/risk/audit.py out
python v53/risk/selection.py inputs previously-verified-bms prior-replay-samples
python v53/risk/matched_players.py observations.zip out
python v53/risk/pattern.py out
python v53/risk/calibrate.py entries.json mapping.json observations.zip out
python v53/risk/install.py restore/native
c++ -std=c++17 -O2 -Irestore/native/LR2/chart_radar v53/risk/hand_replay.cpp -o hand_replay
./hand_replay inputs/*.bms > out/hand-layouts.tsv
python v53/risk/controls.py ./hand_replay out
c++ -std=c++17 -O2 -Irestore/native/LR2/chart_radar v53/human/hand_windows.cpp -o hand_windows
python v53/risk/preserve_windows.py ./hand_windows inputs
python v53/risk/direct_study.py out/hand-layouts.tsv out
c++ -std=c++17 -O2 -Irestore/native/LR2/chart_radar v52/replay_one.cpp -lsqlite3 -o game_replay
python v53/risk/game_controls.py ./game_replay out
mkdir -p out/new-cache
./game_replay out/new-cache out/direct.tsv inputs/*.bms
python v53/risk/catalog.py restore/native/LR2/chart_radar out/direct.tsv out/pattern-scores.tsv.gz out
python v53/risk/bands.py
```

설치는 v53/restore.py로 복원한 v52 헤더에 한 번 수행한다. pattern.py가 만든 pattern_weights.hpp와 커밋된 파일이 같아야 한다. 기존 B는 v53/builds에 별도 보존한다.
