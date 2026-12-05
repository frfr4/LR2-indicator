# JACK·CHORD·TECH 소스와 실제 동작 검증

**JACK의 기존 가속 역전 두 원인을 분리했고, 실제 제품 호출 경로에 연결한 공통 수정으로 확인한 원시·표시 역전이 0이 됐다.** 기존 v54 제품은 보존했으며 수정은 별도 native include tree에서 검증했다. 학습 계수는 [model](../model/) 담당 경로와 결합한다.

## 완료한 소스 수정

현재 제품은 원본을 배속한 뒤 microsecond로 다시 반올림하면 정규화된 모양도 미세하게 바뀐다. 1.5초 회복 블록 경계에서 그 차이가 크게 증폭됐다. 같은 4타를 포함한 합성의 JACK이 1배속 66.492467에서 1.02배속 62.774823으로 낮아졌다. 원본 모양을 먼저 정규화하는 실제 제품 경로에서는 62.672394 → 66.492467 → 68.270465로 증가한다.

별개 구절 뒤의 첫 단타 하나가 전곡 `independentReturn`을 켜는 문제도 있었다. 새 지원 규칙은 각 속도 적분 sample의 회복 블록 안에 실제 같은 레인의 앞·뒤 타건 관계가 있는지 확인한다. 지원된 블록의 전체 타건 이력은 유지한다. 별개 단타가 다른 구절의 JACK을 켜는 합성은 세 속도 모두 정확히 0이 된다. 최종 점수에 epsilon을 대입하거나 점수를 정렬해서 맞추지 않았다.

| 검증 묶음 | 원본·합성 수 | 고유 배치×속도 조건 | 두 장비 특징 행 |
|---|---:|---:|---:|
| 사전 선택 원본 + TOTAL 대조 | 7 | 126 | 252 |
| 물리 합성 | 27 | 486 | 972 |

배속은 0.98 / 1 / 1.02, 배치는 고정된 여섯 개다. native 제품 점수는 장비 두 행이 공유하며, 이를 독립된 예측 두 개로 세지 않는다. 각 native 조건은 원본 TOTAL과 기본 TOTAL을 따로 측정했다.

- 고유 native 속도 비교 **408쌍에서 JACK 반올림 전·표시 역전 0**. CHORD도 0이다.
- 같은 BMS의 기존 v54와 비교해 NOTES/DELAY/STAMINA/SCRATCH/SOF-LAN 및 표시 EASY/HARD의 최대 차이는 **0**이다. TECH의 반올림 전 값도 이 소스 수정으로 변하지 않는다.
- 새 6개 물리 특징은 장비별 816개 속도 쌍, **4,896개 scalar 비교에서 감소 0**이다.
- 기존 2,835개 clock 전체를 수정 소스로 다시 계산했다. JACK 원시값 250개만 달라졌으며 최대 차이는 0.0704668이다. 모두 감소했고 기존 양수가 0이 된 실제 clock은 없었다. 나머지 다섯 native 재타 외·TECH 축은 정확히 같았다.
- 기존 TECH의 매우 작은 원시 가속 역전은 별도 기록한다. 이번 소스 수정만으로 TECH 내부 계산까지 고쳤다고 주장하지 않는다.

[소스 검증 집계](source-validation.json) · [정규화/블록 경계 원인 분리](clock-diagnosis.json) · [동결 소스](source-lock.json) · [실제 호출 경로와 물리 항 설명](source-review.md)

## 새로 적합할 물리 근거

`mechanics.hpp`의 6개 항은 긴 레인 재입력, 반복 그립, 짧은 직접 인계 각각에 실제 복귀 간격과 미회복 손가락 부채를 가격화한다. 같은 타수와 속도에서도 고정 화음·공통 키 없는 반복 교대·새로 바뀌는 그립을 비교한다. 새 그립 합성도 충분히 길면 동일 그립이 다시 등장하므로 비용을 무조건 0으로 만들지 않는다. 늦은 실제 복귀는 빠른 반복보다 작은 비용을 낸다.

숫자 정답을 새로 만든 것이 아니며, 기존 축의 점수를 빼서 이 여섯 항을 만들어내지도 않는다. TOTAL, 곡명, MD5, LN 판정과 타 축 점수는 특징 입력에 없다. 원래 건반 행을 삭제해 가짜 인접 연타를 만들지 않는다. 같은 레인의 비인접 긴 축 등 이 여섯 항이 직접 나타내지 못하는 경우는 기존 경로의 범위로 남는다.

사전 선택한 다섯 원본은 모두 LN 0이다. 두 방향 검사 사례의 TOTAL/default는 430/493, 900/875라서 Heart To Heart·Liberte와 같은 극단 TOTAL 현상으로 대표를 취소할 근거는 없었다. 구절 위치와 원본 체크섬·타수는 [동작 근거](evidence.json)에 있으며 개인 역할 판정과 개별 예측은 공개하지 않는다. 여기서 검사한 volcanic 차분은 이전 3곡 패널의 volcanic과 다른 원본이다.

[6항 사전 동결](mechanics-v2-lock.json) · [적합 전 v1 수정 사유](prefit-v1.json) · [v1 원문 복원 지문](prefit-v1-snapshot.json)

## 제품 연결과 원본 정밀도

`install_source.py`는 새 private include tree를 만들고 `returns_o::observe`의 JACK/CHORD `Gesture+2` 계산만 연결한다. `observeAt` 관측과 게이지 입력은 그대로다. `display_source.hpp`와 `return_support.hpp`의 지문은 `source-lock.json`에 고정했다. 최종 제품 캐시·카탈로그 설치는 상위 v57 통합 경로에서 별도로 처리한다.

보관 clock은 microsecond 정밀도여서 사라진 원본의 더 정밀한 시각을 복구할 수 없다. 따라서 현재 실제 BMS의 v54와 후보를 직접 비교하고, **이전 공개 카탈로그와 현재 BMS v54의 차이**를 후보 변화와 별도 집계한다. `product_probe.cpp`는 실제 v44 경로와 S의 EASY/HARD 각 163개 좌표·원시 예측·비용·traits까지 출력한다. 개인 출력은 private에 저장한다.

처음 private clock 2,835개에서 전체 원본을 외부 서비스로 복원하려던 작업은 자동 승인 검토가 차단했으며 재시도하지 않았다. 현재 상위 통합 담당자가 검증된 공개 Git 카탈로그 2,640개의 공개 식별자만 읽는 별도 경로를 사용한다. 로컬에서도 공개 목록과 일치하고 내용 MD5가 맞는 원본 36개를 재사용했다. 이 폴더의 `native_catalog.py`는 네트워크 요청 없이 준비된 공개 원본을 읽어 두 native 경로를 비교한다. 실패 원본은 전체 분모에서 빠지지 않는다.

## 실제 원본 1,491개에서 동결한 중간점

공개 목록만 사용하는 추가 외부 조회도 자동 승인 검토에서 거부되어, 상위 담당자가 모든 원본 조회를 중단하고 사용자의 명시적 승인을 기다리는 상태다. 현재 확보한 **1,491개 / 전체 2,640개**를 고정했다. 미확보 원본은 **1,149개**, 확보 원본의 native 계산 실패는 **0개**다. 전체가 완료됐다고 판정하거나 부분 표를 완성 카탈로그로 만들지 않았다.

[고정 부분 native 검산](source-native-catalogue-partial.json)의 같은 BMS v54 대 후보 비교에서 다른 다섯 축, TECH raw, S의 EASY/HARD 각 163개 입력, 게이지 비용, 반올림 전 S, 표시 EASY/HARD와 traits는 모두 정확히 같다. 기존 배포 표와 같은 BMS v54 사이에는 별도로 **SCRATCH 2곡의 0.01, HARD 1곡의 0.01** 차이가 있다. 이 차이는 새 후보가 만든 변화가 아니며, 기존 표의 비대상 열은 원문 그대로 보존한다.

정밀한 원본 BMS와 microsecond 보관 clock에 **같은 최종 R5 함수**를 적용해도 JACK은 최대 4.56, CHORD는 0.01의 표시 차이가 났다. TECH는 같았다. 이 정밀도 효과와 계수 변경을 분리했고, clock 역할 검증을 원본 BMS 역할 검증으로 자동 승계하지 않았다. 실제 확보된 역할 표본에 대한 별도 재검산은 [R5 실제 원본 역할 결과](../model/rounds/R5/actual-native-1491.json)에 있다.

차이가 가장 큰 당시 완료분 1,487개 중 3개를 **사후 계산 진단**으로 골랐다. 새 학습 정답이나 독립 정확도 표본으로 사용하지 않았다. 세 원본의 6개 배치·3개 속도·2개 장비 행을 측정한 고유 native 속도 비교 **36쌍에서 최종 R5 JACK/CHORD/TECH의 raw·표시 역전은 모두 0**이다. [정밀도 차이와 추가 가속 검사](precision-validation.json)

`catalogue.py`와 `catalogue_replay.cpp`는 최종 공개 제품 헤더의 `runtime::raw(Terms)`를 직접 호출한다. 전체 2,640개 검산이 끝난 뒤 actual BMS의 8개 항에서 J/C/T 세 열만 새로 계산한다. 나머지 12개 열은 원래 문자열 그대로 보존하고 기존 live-native 차이, 입력 지문과 새 캐시 식별자를 기록한다. 전체 검산이 없는 현재 상태에서는 카탈로그 생성을 거부한다.

### 승인 뒤 이어갈 로컬 검산

외부 원본 복원 재개는 상위 통합 담당자의 명시적 승인 절차를 따른다. 아래 두 명령 자체는 네트워크 요청을 만들지 않는다. 원본이 다시 확보될 때 기존 1,491개의 native 캐시를 재사용하며, 이미 동결한 `partial` 보고서와 private 합본은 보존한다.

```sh
python3 -BS v57/motion/native_catalog.py \
  /workspace/scratch/7d644b5306c4/v57-private/public-originals \
  /workspace/scratch/7d644b5306c4/v57-private/motion \
  /workspace/scratch/7d644b5306c4/v57-private/motion/native-v54-probe \
  /workspace/scratch/7d644b5306c4/v57-private/motion/native-source-probe

# source-native-catalogue.json의 2,640개 전체 검산이 성공한 뒤에만 생성된다.
python3 -BS v57/motion/catalogue.py \
  /workspace/scratch/7d644b5306c4/v57-private/motion/source-candidate \
  /workspace/scratch/7d644b5306c4/v57-private/motion \
  /workspace/scratch/7d644b5306c4/LR2-indicator/v57/motion/catalogue
```

최종 후보 표의 예정 경로는 `v57/motion/catalogue/charts-v57.tsv.gz`이며, 현재는 생성하지 않았다. 완료 후에는 2,640개 실제 원본 역할·전체 비교와 제품 통합을 다시 확인해야 한다.

## 재현 경로

```sh
# 기존 제품에 쓰지 않고 새 private 디렉터리에 source 후보를 설치한다.
python -BS v57/motion/install_source.py "$V54_NATIVE" "$NEW_PRIVATE_CANDIDATE"

# 완료된 source-only matrix와 기존 2,835 clock의 보존/가속 검산.
python -BS v57/motion/verify_source.py "$MOTION_PRIVATE" "$V57_MODEL_PRIVATE/basis.jsonl.gz"

# 이미 준비된 공개 원본의 실제 v54/candidate 비교. 네트워크 요청 없음.
python -BS v57/motion/native_catalog.py "$PUBLIC_ORIGINALS" "$MOTION_PRIVATE" \
    "$BASELINE_PROBE" "$CANDIDATE_PROBE"
```

이 폴더의 소스 계측·추출·counterfactual 진단은 모형 적합 수에 포함하지 않는다. 실제 축 가격 적합과 각 fold 계수·전체 역할 비교는 상위 model의 실행대장을 따른다. Windows 빌드·패키징·배포는 수행하지 않는다.
