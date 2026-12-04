# 선수별 2차원 성향을 EASY 보조값에 반영한 S

선수 성향으로 BEST를 설명하는 2차원 모형은 공개 EASY를 가릴 때 1차원 모형보다 평균오차가 낮았다. 이 결과를 본 뒤 EASY만 바꾼 가설 하나를 정하고, 해당 2차원 모형의 학습과 앞선 가림 비교에서 제외한 개발 fold 4에서 한 번 검사했다. 이 fold는 이전 S 연구가 이미 평가한 곡군이다. [선수 성향 연구 사전 명세](protocol.md)

원래 fold 0~3의 개발 차분 1,640개 중 공개 EASY가 없는 845개를 확인했다. S에 유효한 EASY 보조값이 있던 600개 중 454개는 같은 선수 표본에서 구한 2차원 추정과 1차원 추정의 차이를 기존 보조 별값에 더했다. 기존 보조값이 있지만 선수 표본이 부족한 146개는 조정량 0을 썼다. 기존 보조값이 없던 245개는 학습에 추가하지 않았다. 보조값의 유효 상태, 지지 수, 정보량, 기존 가중치, 공개 정답, R 및 HARD 계수는 보존했다. 이 보조값은 오프라인 EASY 계수 학습에만 사용한다. [조정량 생성](transfer_sources.py) · [게임 모형 재적합·검산](transfer_game.py)

기존 R과 S의 두 게이지를 원래 개발 기준의 1,640개에서 재적합하고, S의 원래 혼합 및 R 예측 20%를 적용했다. 보호한 387개 중 공개값 196개·140원곡군에서 S의 세 MAE, 중앙값, 90백분위, 엄격 적중 수가 [기존 원문](../fingering/results/controlled.tsv)과 일치했다. 후보에서는 EASY 한 게이지만 재적합했다. 새 설정 1개·신규 EASY 적합 1회, 기준 재현 4회다.

판정은 예측값 확인 전에 EASY·격차 MAE 모두 감소, 양쪽 90백분위 비악화, EASY 엄격 적중 수 유지, 387개 HARD 예측의 반올림 전 비트 일치로 정했다. 별값은 기존 S와 같이 0.01 단위로 변환해 평가했다.

| 항목 | 기존 S | 보조 EASY 변경 | MAE 변화의 원곡군 재표집 95% 범위 |
|---|---:|---:|---:|
| EASY MAE | 0.94179 | 0.94122 | −0.00536 ~ +0.00426 |
| HARD MAE | 0.75469 | 0.75469 | 0 ~ 0 |
| 격차 MAE | 0.80893 | 0.80510 | −0.00854 ~ +0.00077 |
| EASY 90백분위 | 1.855 | 1.865 | |
| 격차 90백분위 | 1.640 | 1.640 | |
| EASY 엄격 적중 | 50 / 196 | 49 / 196 | |

**EASY 엄격 적중과 90백분위에서 탈락해 S를 유지했다.** 원곡군 단위로 2,000번 재표집한 평균오차 변화 범위는 0을 포함한다. EASY 4~15 미만 90개에서 엄격 적중이 21개에서 20개로 줄었다. EASY 25~28은 2개뿐이어서 이 구간의 일반화 여부를 판단하기 어렵다. 원래 보호군의 387개 HARD 예측은 비트 단위로 일치했다. 적합 제외 808개는 열지 않았다. [구간별 결과](results/transfer/metrics.tsv) · [동결 입력 해시와 판정](results/transfer/decision.json)

## 재현

저장소 밖 개인 폴더에서 `transfer_sources.py`로 생성한 EASY 조정 명세와 TSV를 같은 위치에 둔다. 표에는 차분별 보조 난도나 선수별 기록을 포함하지 않는다.

```sh
umask 077
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python -B v53/psychometrics/transfer_game.py baseline "$PREPARED" "$PRIVATE/psychometric-transfer"
python -B v53/psychometrics/transfer_game.py evaluate "$PREPARED" "$PRIVATE/psychometric-transfer" \
  --adjustments "$PRIVATE/psychometric-transfer/easy_adjustments.tsv" --out "$PRIVATE/transfer-report"
diff -qr v53/psychometrics/results/transfer "$PRIVATE/transfer-report"
```
