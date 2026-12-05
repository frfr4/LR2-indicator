# 게이지 재학습 입력 복원

2026-12-05에 GitHub Actions의 원측정 ZIP 12개, 공개 리커맨드 입력과 BEST 관측 ZIP을 다시 내려받아 기존 체크섬과 대조했다. `universe.tsv` 6,238행은 기존 SHA-256 `58bdf42ad93cc6d6693f59725837d4ce33d728a52d5643ed30998681f4e0b313`과 같다. 실제 시각 보유 2,835차분의 `clocks`도 기존 SHA-256 `848c728013b5b0f68ad28441b5f2fd6fec9ed45def059985c06bcec74b8670a7`과 같다. 원자료를 새로 추정한 것이 아니라 원래 입력을 복원했다.

복원한 OpenLR2 S+JACK 소스에서 손동작 720개, 타건 순서 72개, R의 73좌표와 게이지 비용을 재생성했다. 기존 S의 163좌표를 구성하고 설치된 R/S 계수를 C++에서 직접 평가한 결과, **2,835차분의 EASY/HARD 표시값 5,670개가 보존된 S 표와 모두 같다.** 이 단계는 새 게이지 후보 적합에 포함하지 않는다. 6배치×2장비는 한 차분의 반복 측정이다.

## 분할과 파일

행별 입력·공개 정답의 결합·개인별 추정값·보조 목표값은 저장소 밖의 사용자 전용 경로에만 쓴다. 공개 디렉터리는 재현 코드와 집계, 체크섬만 포함한다.

| 파일 | 차분 | 원곡군 | 공개 EASY | 공개 HARD | 용도 |
|---|---:|---:|---:|---:|---|
| `development.npz` | 2,027 | 1,396 | 991 | 981 | 후보 적합·원곡군별 교차검증 |
| `sealed-outside.npz` | 808 | 531 | 258 | 255 | 후보 동결 뒤 평가 |

적합 제외 808개는 과거에도 평가했던 곡군이다. 이번 후보 선정 중 별도 파일로 보관하며, 새로 확보한 미사용 시험 집합으로 부르지 않는다. 원곡군에 묶인 모든 차분·배치·장비는 같은 쪽에 남는다.

주요 배열은 `X[2,N,163]`, `F[2,N,3]`, `Z[2,N,73]`, `hand[N,6,2,6,10]`, `sequence[N,6,12]`, `Y[N,2]`, `md`, `family`, `fold`다. 첫 축의 게이지 순서는 EASY/HARD다. `timed_index`는 원래 2,835행에 대한 위치, `universe_index`는 원래 6,238행에 대한 위치다. 전체 스키마는 [schema.json](schema.json)에 있다.

`S`와 `R`은 설치된 고정 계수를 복원한 입력에 적용한 반올림 전 결과다. `S_archived`와 `R_archived`는 기존 표시값이다. 이 고정 모델은 개발 정답으로 학습된 모델이므로, 고정 예측의 잔차만 개발 전체에서 다시 교차검증해 새 모델의 분할 외 성능이라고 해석하면 누출된다. 새 후보와 기준 S/R을 각 훈련 원곡군 안에서 다시 적합해야 한다.

`aux_-1.npz`, `aux_0.npz`부터 `aux_4.npz`는 원래 SHA256(family) 5분할의 보조 목표값이다. `aux_T1_0.npz`부터 `aux_T1_4.npz`는 `SHA256('T1/'+family)`의 앞 8자리 정수 modulo 5를 사용한 별도 반복이다. 모두 개발 2,027행만 가지며, `easy`와 `hard`의 네 열은 목표값·관측 수·정보량·기울기다. `fold_T1.npz`와 각 T1 보조 파일에 T1 원곡군 배정이 들어 있다. T1 계산은 로드 직후 적합 제외 정답을 NaN으로 바꾸고, 매 폴드의 훈련 공개값으로만 플레이어 능력과 보조 목표값을 다시 구했다. 보류 원곡군과 이미 공개 정답이 있는 행의 보조 목표값은 NaN이다. [T1 집계](auxiliary-T1.json)

## 원본 채보와의 대조

재파싱한 원본 1,007개 가운데 기존 2,835 입력과 겹치는 차분은 629개다. RANK와 실효 TOTAL은 629개 모두 같다. 세 차분은 원본의 미선언/0 TOTAL 상태가 보존 측정에서 기본 TOTAL 값으로 이미 대체돼 있었다. 대조에서는 실제 게이지가 사용하는 기본값 적용 후 TOTAL을 비교했다.

| 비교군 | 차분 | 163좌표 최대 차이 | EASY 원시 최대 차이 | HARD 원시 최대 차이 | EASY/HARD 표시 일치 |
|---|---:|---:|---:|---:|---:|
| 기존 timed | 585 | 0.000002040 | 0.000004884 | 0.000004615 | 585 / 585 |
| 스크래치 끝 시각이 불완전한 잠정 summary | 44 | 0.398690014 | 0.131272410 | 0.128454679 | 15 / 12 |

629개 전체에서 손 배열 최대 차이는 5.12×10⁻¹³, 순서 배열은 5.01×10⁻¹²다. timed의 작은 차이는 보존 입력과 원본 재파싱 계산의 수치 정밀도 차이 범위이며 표시값은 모두 같다. 잠정 summary의 큰 차이는 중립 SCRATCH 좌표와 그 최대/노름 파생 좌표에서 생겼다. 해당 곡에 완전한 원본이 생기면 고정 카탈로그보다 원본 계산이 우선한다는 기존 동작과 구분해 기록한다. 복원 데이터 전체를 완전한 스크래치 끝 시각을 가진 원본으로 부르지 않는다. [전체 대조](native-compatibility.json)

## 재현

`INPUTS`, `PREPARED`, `DATASET`은 공개 저장소 밖의 경로다. `SOURCE`는 S+JACK 계산 소스다. Python·NumPy·SciPy·scikit-learn, C++17과 SQLite가 필요하다.

```sh
python -B v53/workspace/verify_inputs.py "$INPUTS" --assemble
python -B v53/gaugefit/data/prepare.py "$INPUTS" "$SOURCE" "$PREPARED"
python -B v53/gaugefit/data/package.py "$PREPARED" "$SOURCE" "$DATASET"
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -B v53/gaugefit/data/auxiliary.py "$PREPARED" "$DATASET"
python -B v53/gaugefit/data/compare_native.py "$DATASET" "$NATIVE_ORIGINAL_JSON"
python -B v53/gaugefit/data/provenance.py "$PREPARED"
```

`prepare.py`는 단계별 출력 SHA와 소스 지문을 비공개 체크포인트에 저장하며 같은 입력으로 중단 지점부터 재개한다. 실제 시각, 손동작과 순서는 다시 계산하고, 기존의 속도 대조표만 원래 체크섬을 확인하여 사용한다. [복원 집계](restoration.json) · [소스와 입력 SHA](source-sha256.json)
