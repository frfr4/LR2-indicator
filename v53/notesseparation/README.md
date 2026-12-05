# Qualia의 NOTES/DELAY와 전곡 부하 혼입 감사

2026-12-05. **현재 S의 NOTES가 사용자가 정한 폭타·점프스트림(JS)·핸드스트림(HS)에 해당하는 입력만 측정하는지 다시 검사했다. 전곡의 다른 동작이 NOTES를 올리는 간섭과, 화음 없는 단타가 NOTES 보조항을 만드는 경로를 직접 재현했다.** 다만 Qualia의 높은 NOTES 대부분은 실제 2키 이동에 반응하는 기존 본체에서 나온다. 작은 누수 수정으로 이 사례가 해결되지는 않았다. 제품과 배포판은 S이며, 이 폴더의 후보는 제품에 적용하지 않았다.

사용자의 쟁점은 DELAY가 주체인 동작에서 NOTES도 비슷하게 높아지는 이유다. 이미 DELAY 736.53이 NOTES 694.55보다 높다는 순위만으로 요구를 충족한 것으로 보지 않는다. 실제 2키 입력이 많다는 분석은 현재 식의 원인 설명이며, 그 입력 전체를 폭타·JS/HS로 분류하는 것이 맞다는 검증은 아니다.

[계산 경로·반증·원인별 상세 감사](audit.md) · [최신 인수인계](인수인계.TXT) · [Qualia 기준 출력](results/qualia-baseline.json)

## 확인된 문제

### 같은 NOTES 구절 뒤의 별개 동작이 점수를 바꾼다

아래 세 조건은 앞의 핸드스트림 원본과 시각이 같다. BPM 60, 정배치에서 본문 뒤 16 beat, 즉 16초를 쉰다. 마지막 표식의 시각도 같고, 그 사이에 붙이는 동작만 바꾼다.

| 뒤 구간 | NOTES | NOTES motor | 공통 pressure |
| --- | ---: | ---: | ---: |
| 비어 있음 | 119.03 | 171.997327 | 111.806172 |
| 다른 건반의 단타 흐름 | 174.27 | 171.997327 | 480.309018 |
| 한 건반 연타 | 248.93 | 171.997327 | 1288.346042 |

NOTES motor는 변하지 않았다. 뒤 구간의 전곡 pressure가 core·강도 확장 등에 쓰이면서 NOTES가 올라간다. 마지막 `actionLoad`도 단타를 포함한다. 같은 대조를 6 BPM·6배치·3개 뒤 구간으로 실시한 **108쌍 모두**에서 NOTES가 바뀌었고, 증가량은 50.29~833.22점이었다. 실제 NOTES 구절의 동작과 해당 구절에 동시에 걸리는 부담, 떨어진 구절의 전곡 최댓값을 구분하지 못하는 경로다. [전체 조건](results/controls.tsv) · [집계](results/controls-summary.json)

### 원본에 화음이 전혀 없어도 A/B 보조항이 생긴다

일정 50ms 간격의 서로 다른 건반 단타 8,192개에서 NOTES motor는 0, 입력 합치기도 0인데 S NOTES가 23.49였다. `transfer::keys`의 Flow A/B가 화음 조건 없이 단타 전이까지 세는 경로다. 현재 또는 이전 행에 실제 화음이 있을 때만 이 보조 근거를 세는 좁은 후보 `notes_input::assist`에서는 0이 된다. 4,096타 난수 단타는 0.47→0, 같은 8,192타의 규칙적인 순환은 0→0이었다. 다른 일곱 축은 같다. [독립 재현 3조건](results/single-audit.json) · [실행기](single_audit.py)

## Qualia에서 확인한 것과 확인하지 못한 것

원본은 MD5 `3544024ea5deff997deb4ce2ce5dbfc2`, SHA-256 `461aec21034e4cf0d96bd69fe62b092aeb61af2c0d78fa8aab1c643104ee38d4`다. BPM 133, RANK 3, TOTAL 750, 2,900타이며 S 직접 계산은 화면과 카탈로그의 여덟 축·EASY/HARD·평균/최대 밀도를 재현했다. [원본 구조 집계](results/qualia-structure.json)

| 계산 | NOTES | DELAY |
| --- | ---: | ---: |
| 현재 S | 694.55 | 736.53 |
| A/B만 실제 화음 전이로 제한 | 694.37 | 736.53 |
| 위 수정과 함께 NOTES 입력을 엄격한 원본 시계로 재측정 | 694.37 | 736.53 |

원본 건반 1,596행 중 1,081행은 실제 2동시다. 인접 행의 1,357쌍이 균등한 32분 간격 약 56.391ms이고, 그중 956쌍은 공통 건반 없는 2키→2키 전환이다. 기존 Flow는 이 전환을 여러 관측에서 NOTES로 센다. `transfer::gestures`를 거쳐도 1,596행이므로 가짜 동시치기를 대량으로 만든 것이 이번 주원인은 아니다. 양손 모두 단타 한 개씩 유지하는 전환과 한 손의 화음 폭·손 넘김을 포함하는 전환도 함께 존재한다.

694.55의 마지막 눈금은 본체 684.010122 + 속도 7.921831 + 누적 2.613874다. 공통 pressure를 0으로 만든 진단값 614.89와의 차이는 압력 신뢰보정까지 바꾸므로 밀도의 가산 기여도라고 해석하지 않는다. 대부분의 값은 그 이전 Flow 본체에서 이미 만들어졌다. **현재 두 수정 후보는 Qualia의 주축 구분 문제를 해결하지 못했다.**

6배치×7배속의 42조건에서 원본 시각·동시 입력·판정 타수·TOTAL·스크래치를 유지했다. 반올림 전 JACK의 인접 가속 비교 36건은 모두 증가했다. 배속 1에서 NOTES는 정배/미러 694.55, 1357246/6427531 704.94, 1324657/7564231 691.53이었다. 6배치는 한 원곡의 반복 측정이다. [변환 전체 출력](results/qualia-transforms.jsonl) · [검산 요약](results/qualia-transform-summary.json)

## 두 후보를 구별한다

[notes_input.hpp](notes_input.hpp)는 원인을 분리하기 위한 두 함수를 제공한다. 어느 쪽도 다른 축 점수, 곡명, 난도표 등급, 원하는 우승 축이나 점수 상한을 읽지 않는다.

[assist.patch](assist.patch)는 좁은 A/B 교정에 해당하는 실제 S 소스 한 조건의 변경이다. 복원본에서 적용 가능성을 검사했지만 제품에 적용하지 않았다. 이 패치만 적용하고 예전 카탈로그·캐시를 그대로 배포하면 새 계산과 표시값이 섞이므로, 독립적인 완성 배포 패치로 취급하지 않는다.

| 후보 | 바꾸는 입력 | 현재 판단 |
| --- | --- | --- |
| `assist` | 기존 Flow 관측 중 A/B만 실제 화음이 포함된 전이에서 다시 센다. | 원본 단타 누수 2조건을 수정했다. 전곡 간섭과 Qualia 분류는 남는다. |
| `sourceClock` | NOTES만 원본의 엄격한 동시 입력으로 재측정하고 A/B를 수정한다. | 근접 시차의 실제 동시 그립 가능성을 무시할 수 있어 제품 후보로 채택하지 않았다. |

20개 구조×6 BPM×6배치의 720조건에서 두 후보의 다른 일곱 축 변화는 0이고, JS/HS/넓은 그립 108조건은 모두 양수를 유지했다. 스크래치 추가 시 건반 NOTES와 전체 미러의 NOTES도 일치했다.

원본이 단음인 324조건 중 규칙 단음 흐름·단음 재타 144조건은 S도 이미 NOTES=0이다. 나머지 180조건은 1ms 미만 시차를 포함하는 시차 분해다. 이들은 원본에는 동시타가 없지만 사람이 한 그립으로 처리할 수 있는지가 별도 문제다. 엄격한 후보가 이를 모두 0으로 만든 결과를 “180개 오판 수정”으로 세지 않는다. 병렬 2음 흐름도 새 7키 역할 가설을 비교하는 진단군이며 NOTES=0 정답으로 사용하지 않았다.

두 후보 모두 앞의 **구절 간섭 108쌍을 해결하지 못했다.** 이전 연구에서 선정해 원본을 이미 확보한 14차분과 Qualia를 합친 15차분에서도 S 여덟 축은 배포 카탈로그와 정확히 일치했다. 이 표본은 발광 1·3부터 25와 Overjoy 8까지 걸치지만, 새 독립 검증 자료나 각 구간의 정확도 표본을 뜻하지 않는다. [실물 비교](results/real-charts.tsv) · [실물 집계](results/real-summary.json)

## 학습과 EASY/HARD에 대한 의미

S의 `chartLamps`는 `conversion::neutralActions`를 통해 같은 `Sections.actions`의 동작값을 읽는다. NOTES 관측 변경은 레이더 표시에만 머무른다고 가정할 수 없다. 수정된 actions를 게이지에도 공유시키는 조건을 별도로 계산했더니 엄격한 후보의 합성 최대 변화는 EASY 3.44, HARD 3.48이었다. A/B만 제한한 후보는 실물 15개 중 HARD가 최대 0.01 달라졌다.

전곡의 다른 동작이 NOTES를 키우는 입력은 패턴별 역할 학습과 동작 설명을 방해할 수 있다. 이 결과만으로 과거 학습 부진의 전부가 그 경로 때문이었다거나, 새 입력의 재학습 성능이 좋아졌다고 결론내릴 수 없다. **이번 신규 적합은 0회**이며 개인 BEST·주축 판정 원문·과거 비공개 체크포인트를 복원하지 않았다.

제품 적용 전에 NOTES 고유 동작과 그 동작 시점의 실제 부담을 연결하고, 전곡 pressure·Unit·마지막 load의 비해당 구절 간섭을 함께 해소해야 한다. 속도나 동시음 개수 하나로 Qualia만 낮추는 규칙은 채택하지 않는다. 카탈로그·캐시와 게이지 입력의 적용 범위를 함께 정해야 하며, 현재 S 캐시를 수정된 계산값으로 간주하지 않는다.

## 재현

원본 BMS와 타건 덤프는 저장소 밖에서 보관한다. `restore_s.py`로 고정 S 소스를 복원한 뒤 다음 Linux 계산 도구만 컴파일한다. 게임·Windows 빌드·워크플로 실행은 포함하지 않는다.

```bash
python3 -B -S v53/notesseparation/build.py "$NATIVE_S" "$PRIVATE/notes" \
  v53/notesseparation/results/build-provenance.json

python3 -B -S v53/notesseparation/controls.py "$PRIVATE/notes/controls"
python3 -B -S v53/notesseparation/run.py \
  "$PRIVATE/notes/controls/controls.json" "$PRIVATE/notes/probe" \
  v53/notesseparation/results --jobs 4

python3 -B -S v53/notesseparation/single_audit.py \
  "$PRIVATE/notes/probe" "$PRIVATE/notes/single-audit" \
  --summary v53/notesseparation/results/single-audit.json

python3 -B -S v53/notesseparation/real_audit.py \
  "$PRIVATE/strategy-20261205" "$PRIVATE/notes/charts/3544024ea5deff997deb4ce2ce5dbfc2.bms" \
  "$PRIVATE/notes/probe" v53/notesseparation/results

"$PRIVATE/notes/transform_probe" \
  "$PRIVATE/notes/charts/3544024ea5deff997deb4ce2ce5dbfc2.bms" \
  > "$PRIVATE/notes/qualia-transforms.jsonl"
```

합성 자료는 최신 `controls.json`의 경로만 읽는다. 같은 출력 폴더의 오래된 BMS 전체를 glob하지 않는다. 계산기는 입력의 MD5·SHA-256과 생성기 판본을 검사한다. 컴파일 입력과 바이너리는 [빌드 출처](results/build-provenance.json), 합성 원본 해시는 [계산 출처](results/controls-provenance.json)에 있다. 원본 관측기의 per-note 결과와 개별 플레이 자료를 이 결과 폴더에 복사하지 않는다.
