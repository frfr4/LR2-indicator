# v54 NOTES 표시 입력의 동작 귀속

사용자의 o8(2) 후속 요청에 따라 연구용 후보만 남기지 않고 실제 `v44::measure → v44::scores` 경로에 적용할 NOTES 관측을 만들었다. `notes_display.hpp`와 `native.patch`가 제품용이다. 기존 점수 계수와 손동작 모형은 유지하면서, NOTES에 해당하는 동작의 관측만 NOTES의 공통 압력·환산 프로필·마지막 부하에 넣는다.

이 수정은 **Qualia의 일정한 2→2 이동을 NOTES와 DELAY 중 어디에 귀속해야 하는지 확정한 분류기**가 아니다. 실제 JS/HS와 별개 구절의 부하가 섞이는 구체적 경로를 고친 것이다. 새 학습 적합은 0회다.

## 제품에 들어가는 계산

`Sections.actions`와 `Sections.actionLoad`는 EASY/HARD 학습 입력으로 계속 쓰인다. 둘을 수정하지 않고 `Sections.notesDisplay`에 NOTES 표시용 `Reading`, peak, work를 따로 저장한다. `v44::scores`는 기존 여덟 축을 계산한 뒤 NOTES 한 축만 이 별도 관측으로 환산한다. 다른 일곱 축과 EASY/HARD를 다시 보정하거나 NOTES에서 다른 축의 점수를 빼지 않는다.

1. **A/B 보조항:** 원래 서로 다른 레인의 단타→단타도 익숙함/새로움 보조항에 들어갔다. 현재 또는 직전 원본 행이 실제 화음인 전이만 이 두 보조항에 기여한다. 단타를 삭제하지 않으며, 손동작 이력은 그대로 업데이트한다.
2. **공통 압력:** 기존 prepared clock에서 실제 Flow 동작이 발생한 행에만 `cadence::Hands`의 압력 impulse를 귀속한다. Flow 동작이 없는 빠른 단타 구간의 최대 압력과 누적량을 전곡 NOTES에 복사하지 않는다.
3. **환산 프로필:** 모든 원본 행을 `articulation::Hand`에 입력하여 손·레인 이력을 보존한다. 프로필의 누적 impulse만 같은 Flow 동작 기여도로 가중한다. 원래 `physicalUnit` 계수는 바꾸지 않는다.
4. **마지막 NOTES 부하:** 원래 인접 행의 fresh 건반·손 점유를 그대로 계산하고, 위 동작 기여도로 peak/work에 넣는다. 행을 걸러 붙여 새 이웃이나 재입력을 만들지 않는다.

Flow 자격은 기존 `independent::measure`의 실제 impulse와 맞췄다. 새 건반이 있는 화음 입력은 원래 jump/fresh 항에 대응한다. 화음 뒤의 서로 겹치지 않는 단타는 원래 `moving × recover(dt, .265)`에 대응한다. 따라서 16초 뒤에 나오는 단타 한 개가 이진 자격만으로 전체 한 타의 NOTES 부하를 받지 않는다. 첫 행에는 이전 전이가 없으므로 자격을 주지 않으며, `135→13` 또는 `135→1`처럼 공통 건반만 남기는 전이도 제외한다.

`event_candidate.hpp`는 최종 평가한 동일 수학의 재현용 사본이다. 제품 `notes_display.hpp`에 같은 helper를 내장했다. 공통 설치기는 제품 헤더 한 개만 복사하면 된다. 외부 인터페이스는 다음과 같다. 마지막 두 인자는 기존 호출부 호환용이며 제품 내부에서 사용하지 않는다.

```cpp
auto display = chart_radar::v54::notes::measure(
    keyboard, originalFlowReading, legacyPeak, legacyWork);
```

## 확인한 결과

최종 검산은 기본 원형 20종×3 BPM×6배치 360조건, 긴 순수 단타 3조건, prefix 72조건, 체크섬을 확인한 실제 원본 15차분으로 구성된 **450조건**이다. 같은 원형의 변환은 독립된 사람 평가나 학습 횟수가 아니다. [최종 조건별 결과](results/event/conditions.jsonl.gz)와 [집계](results/event/verification.json)에 보존했다.

| 검사 | 최종 결과 |
|---|---|
| 원본 화음 없는 긴 난수 단타 | NOTES 0.47→0, 23.49→0 |
| JS·HS·변하는 넓은 화음 | 54조건 모두 NOTES 양수 |
| 단타·순수 JACK·고정 pair chordjack·짧은 단타 재타 | 90조건 모두 NOTES 0 |
| 같은 HS 뒤 별개 순수 단타/JACK 구간 추가 | 36/36 표시값 불변 |
| 같은 JS에 스크래치 추가 | 18/18 건반 NOTES 불변 |
| 표시용 관측만 교체한 다른 일곱 축·EASY/HARD | 변동 0 |
| 60→133→360 BPM의 인접 NOTES 비교 | 240쌍 표시값 감소 0 |
| 기존 Flow의 비영 자격과 비교 | 비어 있지 않은 건반 집합 16,129쌍 모두 동치 |

속도 240쌍 검사는 해당 세 BPM의 표시값 검사다. 그 사이 모든 속도의 비반올림 단조성이나 새로운 절대 난도 정확도를 증명한 것으로 읽지 않는다. 실제 설치 경로·캐시·게이지 입력의 별도 검산은 상위 v54 통합 기록에서 확인한다.

최종 제품 helper는 450조건에서 평가 후보와 `Reading`, peak, work가 bit-exact로 같음을 별도로 검사한다. [생산 helper 대조](results/event/production-parity.json) · [컴파일 의존 파일과 실행 파일 지문](results/event/production-build.json)

## 휴식과 prefix의 해석 정정

초기 `notesseparation/controls.py` 대조의 휴식은 **16박**이다. 60 BPM에서는 16초지만, 133 BPM에서는 약 7.218초, 360 BPM에서는 약 2.667초다. 초기 prefix 차이를 전부 “16초 뒤에도 남은 오류”로 해석하지 않았다.

별도로 휴식을 실제 **0.5·1.5·4·16초**로 고정한 144조건을 계산했다. NOTES 직전의 빠른 단타나 JACK은 기존 `Effort::add`의 `hands + .4 × pace`를 통해 실제 동작 시점에 남은 부담을 제공한다. 이 부하는 시정수 2.8초로 회복한다. 이 경로는 그대로 유지했다.

| 실제 휴식 | 같은 NOTES 앞에 구간을 추가했을 때 최종 최대 차이 |
|---|---:|
| 0.5초 | 34.7274 |
| 1.5초 | 26.5806 |
| 4초 | 12.4757 |
| 16초 | 0.1934 |

16초 대조의 S 전곡 관측 간섭은 최대 806.99점이었다. 수정 뒤 남은 0.1934점은 원래 NOTES 동작 시점의 회복 이력이며, 뒤에 붙은 별개 구간의 전곡 최대 압력과 구분된다. 이를 강제로 0으로 맞추려고 원래 손부담을 지우지 않았다. [고정 초 단위 원장](results/event/rest-isolation.jsonl.gz)

또한 기존 원형이 단타로 끝나는 점을 보완해 **마지막 행이 2키/3키 화음**인 JS/HS에 단타/JACK을 덧붙였다. 첫 단타가 마지막 화음과 겹치는지, 4가지 휴식, 3속도, 6배치를 나눈 576조건이다. 16초 뒤 추가 구간의 최종 최대 차이는 반올림 전 `1.28e-10`, 표시값은 전부 0이었다. 1.5초·4초도 표시값은 전부 0이고 0.5초만 최대 0.01이다. [경계 원장](results/event/boundary.jsonl.gz)

## 실제 15차분의 변화와 한계

원본 15차분에서 NOTES 변화는 **−71.74~+28.03점**이었다. 관측을 제한하면 환산 프로필도 바뀌므로 모든 차분이 내려가야 한다고 가정하지 않는다. 그 방향을 맞추기 위한 계수 선택이나 곡별 예외는 두지 않았다. [원본별 비교](results/event/adoption.json)

이 범위는 처음 확인한 15차분의 결과다. 이후 **timed 전체 2,640개** 재계산에서는 감소 2,030개·증가 609개·동일 1개, 변화 **−1371.94~+123.41점**이 나왔다. 큰 변화 6원본을 사후 회귀 fixture로 골라 S/v54 실제 native 경로에서 6배치×3배속씩 총 216회 확인했다. 원본 6개는 8축 카탈로그와 일치했고, clock NOTES/JACK의 반올림 전·표시값 48개도 정확히 일치했다. 각 버전의 72개 가속쌍에서 JACK effort/raw/표시 및 NOTES raw/표시의 하락은 없었다. 최대 감소는 Pressure 귀속, 최대 증가는 기존 Unit 모델의 새 관측 profile에서 발생했다. 사람 난도 정확도나 Unit 증가의 타당성을 새로 검증한 것은 아니다. [사후 외곽값 확인](outliers/README.md)과 [종합 집계](outliers/summary.json)에 원인분해·한계를 별도로 기록했다.

Qualia `[長距離走]`는 **694.55→698.02**다. A/B만 고치면 694.37이었다. 2→2의 대부분이 현재 Flow 본체에 계속 들어가는 의미 분류 문제는 해결되지 않았다. DELAY보다 NOTES가 낮다는 이유로 성공이라고 판정하지 않는다.

미세 시차 단타는 기존 grouping이 준비된 화음 동작으로 해석할 수 있다. 그래서 offset 단타의 NOTES가 양수인 18개 suffix 대조를 확정 오판이나 이번 수정 실패 개수로 세지 않았다. 이 부분은 실제 동작 정의의 별도 미검증 영역이다. JS/HS를 보존하기 위해 모든 2→2를 제거하거나 원본 시차를 무조건 화음에서 제외하지 않았다.

## 보존한 중간 실패

- `scope_candidate.hpp`: 1.5초 간격으로 passage를 나눈 초기 후보다. 단타/JACK suffix의 전곡 간섭은 줄였지만, JACK의 기존 history reset을 NOTES 구절 경계로 쓰는 근거가 없고 임계점에서 큰 변화가 생길 수 있어 제품에 설치하지 않는다. 결과는 `results/verification.json`과 `results/rest-isolation.jsonl.gz`에 남겼다.
- `results/event_binary_gate`: 행 자격을 넓게 잡은 중간 event 후보다. 공통 건반만 남기는 전이와 긴 휴식 뒤 single follower의 기여를 고치기 전 결과다. 당시 헤더는 같은 SHA의 `event_binary_reference.hpp`로 보존했다. 제품은 그 수학을 사용하지 않는다.
- `assist_only_reference.hpp`: A/B만 바꾼 초기 제품 후보의 소스를 그대로 보존한다. 그 단계의 결과를 최종 event 귀속 결과와 섞지 않는다.

## 재현

공개 조건별 JSONL 원장은 gzip(mtime=0)으로 무손실 압축했다. [압축·원문 지문](results/compressed-artifacts.json)에 두 SHA와 행 수를 함께 남겼으며, 재현 실행기는 압축을 푼 원문을 입력받는다. 원본 BMS와 합성 BMS는 저장소 밖에 둔다. `S_SOURCE`는 고정 S 복원본, `PRODUCT_SOURCE`는 v54 공통 설치기를 적용한 실제 게임 소스다.

```sh
python -B v54/notes/build.py "$S_SOURCE" "$PRIVATE/event-probe" "$PRIVATE/build.json" --target event_probe
python -B v54/notes/verify_event.py "$PRIVATE/controls/controls.json" "$PRIVATE/event-probe" "$PRIVATE/controls" "$PRIVATE/result" --originals "$PRIVATE/charts"
python -c "import gzip,pathlib,sys; pathlib.Path(sys.argv[2]).write_bytes(gzip.decompress(pathlib.Path(sys.argv[1]).read_bytes()))" v54/notes/results/event/conditions.jsonl.gz "$PRIVATE/frozen-conditions.jsonl"
python -B v54/notes/verify_production.py "$PRIVATE/frozen-conditions.jsonl" "$PRIVATE/event-probe" "$PRIVATE/production-parity.json" --inputs "$PRIVATE/controls/charts" "$PRIVATE/controls/extra" "$PRIVATE/charts"
python -B v54/notes/build.py "$PRODUCT_SOURCE" "$PRIVATE/installed-check" "$PRIVATE/installed-build.json" --installed
"$PRIVATE/installed-check" "$PRIVATE/charts/3544024ea5deff997deb4ce2ce5dbfc2.bms"
```

`boundary.cpp`와 `event_isolation.cpp`는 같은 C++17/SQLite 설정으로 컴파일한다. 전자는 Flow 자격 16,129쌍과 경계 576조건을, 후자는 고정 초 단위 prefix 144조건을 출력한다. 제품 헤더·설치 패치 외에 연구 helper를 게임 소스에 복사할 필요는 없다.
