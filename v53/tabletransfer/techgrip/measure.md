# 건반 그립 전환의 물리 비용

S가 실제 BMS에서 구성하는 7키 시작 행과 마이크로초 시계를 사용한다. 원본 레인 마스크를 여섯 배치와 두 장비의 S 운지도로 변환한다. 각 손에서 마지막으로 친 그립을 A, 지금 그립을 B로 둔다. A와 B가 손가락을 적어도 하나 공유하면서 하나 이상을 놓고 다른 손가락을 새로 눌렀을 때 피벗으로 센다. 사이에 반대 손만 쳤으면 A는 유지된다. 스크래치 타건과 LN 종료 자체는 이 특징에 들어가지 않는다.

피벗 기여량은 S의 `Hand.act`가 산출한 `0.24 × (Pivot + Separate)`에 `1 + (N−n)/N`을 곱한다. N은 지금 행 전에 해당 손에서 관측한 A 출발 전환 수, n은 그중 A→B 수다. N이 0이면 비예측성 추가분은 0이다. 피벗을 판정한 후 현재 전환 횟수를 갱신한다. 따라서 단독 타건이나 늘 같은 두 그립의 교대에서 예측 불확실성이 저절로 누적되지 않는다. 이 상대 빈도는 전환을 구별하는 입력이며 최종 점수 상한을 설정하지 않는다.

각 손의 잔류량에 매 건반 행 간격의 `exp(−dt/0.24)`를 곱한 뒤 그 손에서 발생한 기여량을 더한다. 양손 잔류량을 각각 0.24로 나눠 제곱합의 제곱근으로 합치고, 전체 건반 행에서 4차 평균을 구한다. 여섯 배치 × 두 장비의 산술평균이 차분 하나의 `work`다. 리커맨드·사람 판정·TOTAL은 이 측정의 입력에 없다. S의 손 지도는 실제 플레이어가 사용한 운지와 다를 수 있다. 높은 배치별 편차는 평균에서 줄어든다.

## 재현

`REPO`는 이 저장소, `OPENLR2`는 복원한 S의 게임 소스, `PRIVATE`는 복원한 비공개 자료 루트다.

```sh
SRC="$REPO/v53/tabletransfer/techgrip"
OUT="$PRIVATE/blind30-followup-20261204/techgrip"
mkdir -p "$OUT"
chmod 700 "$OUT"
c++ -std=c++17 -O2 -I"$OPENLR2/LR2/chart_radar" -I"$OPENLR2/dep/sqlite" \
    "$SRC/measure.cpp" -l:libsqlite3.so.0 -o "$OUT/measure"
python -B -S "$SRC/measure.py" "$OUT/measure" "$PRIVATE/repro/run/clocks" \
    "$PRIVATE/tabletransfer/charts" "$OUT" \
    --extra-charts "$PRIVATE/identifiability-sources/charts" \
    --extra-charts "$PRIVATE/identifiability-sources/external"
c++ -std=c++17 -O2 -I"$OPENLR2/LR2/chart_radar" "$SRC/controls.cpp" -o "$OUT/controls"
"$OUT/controls"
```

2,838개의 MD5를 원본 바이트로 확인한 뒤 카탈로그 시드로 읽었다. 기존 시계가 있는 2,835개는 원본과 시계에서 계산한 부동소수 비용이 전부 같았다. 30개 평가 자료 중 이력 시계가 있는 27개도 그 안에 포함된다. `features.tsv`는 MD5와 비용만 담은 비공개 표로 SHA-256은 `7a8d767e2c2d0fbec0abac32f11648b8bb9ecbd81dd421748b9a227149d26c98`이다. `measure.json`은 원본과 시계의 대조 결과, 소스와 표의 체크섬을 보존한다.

합성 8종·여섯 배치·두 장비·세 속도의 288조건에서 모든 행에 S 손동작 계산을 적용한 비교값과 차이가 10⁻¹⁰ 미만이었다. 실제 손 전체를 함께 뒤집은 대칭 288조건은 정확히 같았고, 인접 순수가속 192쌍에서 하락이 없었다. 같은 그립·단음 교대·비중첩 화음·포함 관계의 그립 전환은 144조건 모두 0이었다. 일정한 두 그립의 교대에서 피벗이 양수인 24조건은 비예측성 없이도 같은 결과였고, 두 후속 그립 중 하나를 선택하는 구절에서 24조건은 비예측성을 켜면 비용이 증가했다.
