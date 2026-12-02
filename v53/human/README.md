# 지력 3~26의 7키 동작 부담

이 도구로 한 차분에서 **어떤 동작이, 어느 지력에서, 얼마나 어려운지** 확인할 수 있다. 건반 수와 타속이 같아도 한 손가락이 반복해서 돌아와야 할 때, 다른 손가락이 눌린 상태에서 그립을 바꿀 때, 짧은 시차를 정확히 칠 때의 부담은 각각 따로 계산한다. 각 축의 가장 부담스러운 동작이 결과에 남으므로 여러 축이 동시에 높을 수 있다.

## 실제 채보 조회

저장소 루트에서 Python, NumPy, SciPy, scikit-learn을 사용한다. 6,238차분의 MD5는 `v53/recovery/data/original-titles.tsv.gz`에서 찾을 수 있다. 아래 명령에서 `--md5`를 생략하면 전곡을 TSV로 출력한다. 두 장비 가정이 기본값이고, `--scenario keyboard` 또는 `--scenario platter`로 한쪽을 조회할 수 있다.

```sh
python v53/human/profile.py --md5 0030e052e7271ff136d9d6ccaebd3659 --skill 3 --lamp hard
python v53/human/profile.py --bms chart.bms --exporter ./export53 --skill 26 --lamp easy
```

새 7키 BMS의 네이티브 exporter 빌드 순서는 같은 폴더의 인수인계.TXT에 있다. 조회는 로컬의 입력과 커밋된 기준표만 사용한다.

| 출력 열 | 읽는 법 |
| --- | --- |
| axis | NOTES·JACK·CHORD·DELAY·SCRATCH·TECH, 지속(STAMINA), 시각 변화(SOF-LAN), 공통 손 부담(hand) |
| limiting_action | 그 축에서 기준 대비 가장 크게 요구되는 동작 |
| measured / reference | 채보의 측정값 / 선택한 지력의 같은 동작 기준값. 1초·4초·12초 단위율과 가중 재타·회복량 등을 서로 같은 단위끼리 비교한다. |
| pressure | 두 값의 비율. 1.2이면 해당 동작이 같은 지력 기준의 1.2배다. 0이면 동작이 없고, 공란이면 필요한 기준의 표본이 부족하다. |
| action_busiest_4s_start_from_first_onset_s / end_s | 그 동작이 가장 몰린 4초 구간. 첫 노트가 0초다. 최댓값을 만든 창이 1초 또는 12초여도 이 두 열의 길이는 4초다. 시각을 복구할 수 없는 누적량은 비워 둔다. |

## 지력 기준이 뜻하는 것

익명 선수의 지력은 별도 기준 곡군에서 남긴 최고 램프 8개 이상으로 추정했다. 각 지력 근처의 개발 채보 중 해당 램프 도달·미달이 모두 관측된 채보에서 각 동작의 가중 90분위를 구했다. 인기 채보가 표본 수만으로 기준을 결정하지 않도록 차분 하나의 가중치를 제한했다. 양의 동작값에 대한 유효 표본이 20차분 이상인 때만 기준을 냈다. 24구간 모두 47개 동작에 이 조건을 충족했다.

이 표가 대표하는 집단은 LR2IR에 기록을 남긴 해당 지력의 선수다. 기록에는 실제 손배치·장비·미스 위치·시도 횟수가 없다. 같은 키를 쓰는 동작으로 손가락 재사용을 근사하며 공통 손 부담의 `busier_hand`는 각 시점에 더 바쁜 쪽을 집계한다. 키보드 스크래치와 비트콘 턴테이블은 두 시나리오로 계산한다. 장비별 수치는 같은 가정을 적용한 기준 채보들과의 비교다.

| 검증 파일 | 내용 |
| --- | --- |
| results/motion-reference.csv, skill-support.csv | 24개 지력별 기준, 유효 표본, 데이터 범위 |
| results/reference-controls.json | 36개 실제 차분의 365열 직접 재현, 합성 채보 대조를 지력·램프·장비별로 검사 |
| results/reference-validation.json, matched-cells.csv.gz | 같은 선수 지력과 비슷한 4초 건반 밀도로 묶어, 동작 부담 상위·하위 군의 실제 최고 램프 미달률을 비교 |
| results/skill-curve-validation.json, skill-curve-bands.csv | 같은 동작값으로 추정한 EASY/HARD 도달 확률의 Brier 점수. 낮을수록 정확하다. |
| results/skill-estimates.tsv.gz, skill-curve-official.csv | 6,238차분의 추정 50% 도달 지력과 공개 램프 난도 오차. 3~26 밖은 방향만 기록한다. |
| results/validation.json, outcome-profiles.tsv.gz | 첫 실험에서 단일 램프의 오차가 가장 작아지도록 동작 가중치를 학습했을 때의 결과. NOTES와 DELAY 분류 실패를 보존했다. |

게임에 들어간 후보와 실행 파일은 `v53/builds`에 있다. 동작별 부담 배율과 최고 램프 도달 지력은 서로 다른 값이다. 고지력 차분에서 예측 범위를 넘어가면 별도 상태로 표시하며, 게임 레이더의 최고점을 자르는 용도로 사용하지 않는다.
