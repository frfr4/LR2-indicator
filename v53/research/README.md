# v53B 패턴 분류 및 리커맨드 눈금 연구

기존 측정 6,238개를 사용한다. 실행 기준은 저장소 루트, Python 3, NumPy, SciPy, scikit-learn, C++17이다. Windows에 포함된 알고리즘은 pattern53.hpp와 native53.hpp다. scale_study.py와 scale_consensus.py는 채택하지 않은 절대 눈금 실험이다.

## 재현

```sh
python v53/research/cohort.py
python v53/research/evaluate.py out
git clone --no-checkout https://github.com/naktazdim/walkure-offline walkure-input
git -C walkure-input show 3836d501cd05da8fd8fd4fdc1881b3115399c55b:assets/data/recommendation-model-entries.json > entries.json
git -C walkure-input show 3836d501cd05da8fd8fd4fdc1881b3115399c55b:assets/data/recommendation-star-rating-mapping.json > mapping.json
# player_check.py는 GitHub에서 생성한 원본 ZIP의 체크섬도 검사한다.
gh api repos/frfr4/LR2-indicator/actions/artifacts/15201065522/zip > observations.zip
python v53/research/player_check.py entries.json mapping.json observations.zip out
python v53/research/scale_study.py out entries.json out/charts-v53.tsv
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python v53/research/scale_consensus.py entries.json out
```

입력 SHA-256은 entries.json `d351121265bb0f726811b85f6c0054cc9199f15de625436648a61a95f943fbb7`, mapping.json `9c7fb867cf4b4403a082b1124cbab6b95a0929155e3b7175569747c5725fa737`, observations.zip `46c151f5536f8c0e2ca2702003e229a712e81bfb3df81bd26e0a7018d08db945`이다. 아카이브가 만료되면 원본 DB의 출처·해시·선수 제외 조건·램프 추출 순서는 .github/workflows/v43-lamp-inputs.yml의 bbe5c657383d73e68fb31d8b53535035bd8a43a2 판에 있다. 재생성한 NPZ의 순서·컨테이너 해시는 원본 ZIP과 달라질 수 있다. 당시 사용한 차분별 결과는 results/player-chart-check.csv.gz에 보존했다.

네이티브 직접 대조는 아래 순서로 실행한다. 작업용 빈 체크아웃에서 수행한다. inputs/에는 results/native-cases.tsv 첫 열의 MD5에 해당하는 BMS 36개를 둔다. v50/collect.py의 fetch_chart는 원본 해시를 검증한다. 재실행할 때도 각 입력을 다시 대조하고 캐시는 비어 있는 새 경로를 사용한다.

```sh
git worktree add --detach candidate ffbb09c0773a6a8c4cd2bdf2dc37091a458d31a2
python -c "import sys; sys.path.insert(0,'v53'); from restore import restore; restore()"
python v53/research/install.py restore/native
c++ -std=c++17 -O2 -Irestore/native/LR2/chart_radar v52/replay_one.cpp -lsqlite3 -o replay53
mkdir -p out/empty-cache
./replay53 out/empty-cache out/native-cases.tsv inputs/*.bms
c++ -std=c++17 -O2 -Irestore/native/LR2/chart_radar v53/research/ablation.cpp -o ablate53
./ablate53 inputs/*.bms > out/ablation.tsv
python candidate/v52/verify.py --charts out/charts-v53.tsv --out out/qualification --qualify
```

마지막 명령의 종료 코드 1은 보존한 31등급 기준의 미달을 의미한다. ZIP 생성·게임 테스트·픽셀 검사의 결과는 별도 Windows build job에서 확인한다.

## 결과 읽기

| 파일 | 단위와 해석 |
| --- | --- |
| results/pattern-summary.json | 전문표별 배열은 등록 수, 1위 수, 상위 2위 수 순서다. 6주축에서 순위를 계산한다. A의 첫 홀드아웃은 81279332에 보존했고 B는 같은 집단을 재검사했다. |
| results/specialist-ranks.tsv.gz | 전문표 양성 하나당 1행이다. 미등록은 음성으로 취급하지 않는다. |
| results/scale-bands.csv | [정수, 다음 정수)별 표본 수와 분위수. [26,27)에는 26 초과도 포함된다. 비교 열마다 참조가 다르다. 6주축과 8축을 함께 기재했다. |
| results/scale-trial.csv, scale-consensus.csv | 3.00~26.00 공식 HARD 표본을 기준으로 개발 곡군의 경험적 중앙 곡선에 대한 잔차와 사용자 예시 구간 적중을 비교한다. |
| results/scale-charts.csv.gz, stella-upper.csv | 1,176개 공식 HARD의 차분별 과대·과소 점수, 별도로 확인한 등록 st11·12 전수. |
| results/lamp-error-summary.csv, lamp-errors.csv.gz | 공개 EASY/HARD에 대한 채보 추정 오차. 25~28에서 0.20 미만, 25 미만에서 0.30 미만을 집계했다. 28 초과의 허용 한계는 정하지 않았다. |
| results/player-summary.json, player-chart-check.csv.gz | 익명 LR2IR 최고 램프와 예측을 대조했다. 해당 곡군을 제외한 다른 기록으로 선수 지력을 추정하고, 공통 Walkure 식별력을 써서 두 난도 추정의 Brier 점수를 비교했다. 사용자 ID는 결과에 없다. |
| results/ablation.tsv | 실제 36차분을 원본·스크래치만 제거·스크래치를 제거하고 게이지도 중립화한 버전으로 계산했다. 최대 4초창의 시작은 실제 채보 시각(초)이다. |
