# 동결한 두 후보로 30개 원본 재생

MD5를 고정한 7키 BMS 원본 30개에 v53S와 동결 당시의 chordstudy·axisroles를 원속으로 적용했다. 신규 적합은 0회다. 이 재생기는 공개 추출 목록과 과거 계수 파일에서만 인수를 받아, 개인 작성용 CSV나 판정 파일을 읽지 않는다.

S의 카탈로그 시드와 게임용 디코더를 쓰고, 여섯 배치 × 키보드·비트콘의 새 동작 비용을 차분 한 개 안에서 집계했다. 실제 플레이 배치는 알려지지 않았다. 두 후보에서 바뀌는 축의 기준값은 S 내부 반올림 전 JACK 및 CHORD다. 두 후보의 추가 운지 분석은 건반 시작 행에 적용된다.

| 동결식 | 적용한 가격 | 30개에서 표시값이 바뀐 축 | 8축 전체 최고 변화 |
| --- | --- | --- | ---: |
| chordstudy | 양손 9.115745665246166, 한 손 0. 열두 조건 평균 비용과 기존 CHORD를 제곱합으로 결합 | CHORD 29개 | 0 |
| axisroles | 단독 재타 0, 앵커 33.75179685850865, 공통 그립 0, 양손 교체 14.725235369175879, 한 손 교체 5.288151640770196. 열두 조건에서 비용의 4차 멱평균을 구하고, 이 값을 10으로 나눈 값의 1.2927291978147741승에 가격을 적용 | JACK 29개, CHORD 29개 | 1 |

제품 S의 실제 8축 240개가 공개 v53s.csv와 모두 일치했다. 기존 2,835개 시계와 MD5가 같은 27개에서도 당시 저장한 시계 기반 동작 비용으로 후보를 재산출했다. chordstudy CHORD, axisroles JACK 및 CHORD 각각 27개 표시값이 일치하고, 반올림 전 최대 차이는 4.55×10⁻¹²였다. 다른 세 차분의 후보 계산에는 이번 원본 재생값이 있다.

| 과거 자료 | 과거 차분 수 | 30개 중 같은 MD5 | 30개 중 같은 원곡군 |
| --- | ---: | ---: | ---: |
| axisroles 개발 차분 | 1,418 | 15 | 17 |
| chordstudy 가격 적합 차분 | 59 | 0 | 0 |
| 기존 레이더 개발군 | 808 | 12 | 15 |
| 기존 레이더 평가군 | 428 | 9 | 9 |
| 기존 실제 시각 보유 차분 | 2,835 | 27 | 28 |

원곡군은 두 후보의 고정 당시 개발 마스크를 다시 읽은 후, 이번 표 통합 작업의 `splits.tsv`에서 같은 원곡과 별칭을 매칭했다. 같은 원곡군 수에 같은 MD5도 포함한다. 이 30개는 원곡 기준 완전한 독립 검증 집합으로 쓸 수 없다.

## 재현

`OPENLR2`는 복원한 v53S 원본 루트, `PRIVATE`는 비공개 학습·BMS 자료 루트다. SQLite 링크 이름은 로컬 환경에 맞춘다. 원본과 개인 판정은 비공개 공간에서 관리한다.

```sh
SRC=v53/tabletransfer/blind30
OUT="$PRIVATE/blind30-review-20261204/candidates"
mkdir -p "$OUT"
c++ -std=c++17 -O2 -I"$OPENLR2/LR2/chart_radar" -I"$OPENLR2/dep/sqlite" \
    "$SRC/replay.cpp" -l:libsqlite3.so.0 -o "$OUT/replay"
python -B -S "$SRC/replay.py" "$PRIVATE/tabletransfer/charts" "$OUT/replay" "$OUT"
OPENBLAS_NUM_THREADS=1 python -B "$SRC/replay_overlap.py" "$PRIVATE/repro/run" "$PRIVATE/tabletransfer/splits.tsv" "$OUT/overlap.json"
OPENBLAS_NUM_THREADS=1 python -B "$SRC/replay_archive.py" "$PRIVATE" "$OUT"
```

결과 `v53s.tsv`, `chordstudy.tsv`, `axisroles.tsv`는 MD5와 소수 둘째 자리 8축이다. `raw_changed_axes.tsv`에는 후보의 수정 대상 세 점수를 반올림 전 정밀도로 보존한다. `replay-manifest.json`은 후보 소스·가격, 원본 SHA-256, 실행 파일, 출력 지문을 기록한다. `replay_overlap.py`는 과거 개발군의 원곡 중복을, `replay_archive.py`는 당시 동결 시계에서의 재현성을 검증한다.
