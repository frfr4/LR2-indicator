# JACK 전반 점검과 제한적 소스 수정

**분리된 구절의 공통 압력이 다른 구절의 JACK에 붙는 경로를 제한하는 소스 수정만 채택했다. 전반적인 JACK 고평가의 해결은 아직 확인하지 못했다.** Windows 플레이판은 S이며 이번 작업에서 게임 빌드·ZIP 게시를 하지 않았다.

[결과와 채택 판단](RESULTS.md) · [재개 인수인계](인수인계.TXT) · [평가 규약](protocol.md)

## 결과

고유 원본1,007개를 확인했다. 현재890개와 이미 사용한 판정144개의 중복27개를 뺀 수다. 동결29원곡의6배치×3배속522조건도 비교했다. 새로운 모형 적합은0회이며, 기존 판정의 반복 평가를 새 외부 인간 평가로 부르지 않는다.

| 후보 | 판단 |
|---|---|
| JACK 최종 단위0.97 | 기존 JACK 주축과 전문표 회귀로 기각 |
| 재입력 사이 구간에만 압력 귀속 | 기전 간섭은 줄였지만 실제 주축과 느린 축/반주 회귀로 기각 |
| 긴 건반 head 공백으로 분리된 구절만 구분 | 특정 구절 간 압력 간섭의 소스 수정으로 한정해 채택 |

채택판은 합성4타+16초 뒤 별개 화음에서53.126477→42.598265로 수정한다. 원래4타는42.595529다. 실제890개에서는 표시변화17개, 최대표시감액0.16점, 반올림전평균감액0.000636점이다. 이 작은 실곡 영향을 전반적인 고평가 해결로 확대하지 않는다. 다른7축과 EASY/HARD 변화0, 인접배속348쌍의반올림전/후역전0, 과거단독JACK10/10과전문표기존순위는보존됐다.

## 실제 소스 적용

기존 S 복원은 별도의 기준 재현 경로로 그대로 유지한다. **새 소스가 필요한 경우 복원된 S의 별도 사본에 아래 설치기를 추가 적용한다.** 이 명령은 빌드나 워크플로를 시작하지 않는다.

```bash
python v53/jackcalibration/install.py /absolute/path/to/restored-S-copy
```

S 원본 파일의 SHA를 확인하고 `tempo_q.hpp`, `catalog.hpp`, 기존 runtime fixture의 TSV 이름을 수정한 뒤 helper를 추가한다. 이미 같은 수정이 적용돼 있으면 내용을 확인하고 변경 없이 끝난다.

| 항목 | 값 |
|---|---|
| 기준 upstream | `09b666a9595d81a1f13126bcf1c1850afa83381b` |
| 기준 S 체크포인트 | `82eae2638a42c0db131bcdb0096f54e34d65618b` |
| recovery 헤더 SHA256 | `e4dd4ad48ac30ca04eedf8ee8439f9dcb870f0f6739ac1da6c611724282be763` |
| 새7키 점수 캐시 | `radar_v53sj_7cf790500fb6610e_chart` |
| 새 선택적 배포표 이름 | `charts-v53sj.tsv` |

새 배포표는 이번에 만들지 않았다. 기존 S의7키 점수 캐시와 S TSV는 새 점수로 재사용하지 않고 선곡 시 원본에서 계산한다. 다른 키 모드와 게이지 통계는 유지한다. **S TSV를 새 이름으로 바꾸는 것은 새 모델 계산이 아니다.** 다음 Windows 빌드를 명시적으로 요청받으면 S 복원 후 이 설치기를 적용하고 새 캐시/runtime 검사를 사용해야 한다. 기존 S 카탈로그6,238행의 점수 일치를 새 모델의 검사로 요구하지 않는다.

## 재현 코드와 검증 자료

- 원본 수집: [corpus_sources.py](corpus_sources.py), [corpus.py](corpus.py), [regression_sources.py](regression_sources.py). 원본과 개별 근거는 저장소 밖에 보관한다.
- 기준 계측: [native_path.cpp](native_path.cpp), [audit_corpus.py](audit_corpus.py).
- 기각 후보: [catalog_unit.py](catalog_unit.py), [native_pressure.hpp](native_pressure.hpp), [chart_probe.cpp](chart_probe.cpp), [historical-regression.md](historical-regression.md).
- 채택한 기전: [recovery-design.md](recovery-design.md), [recovery_pressure.hpp](recovery_pressure.hpp), [recovery-findings.md](recovery-findings.md).
- 실제 원본 평가: [recovery_probe.cpp](recovery_probe.cpp), [run_comparison.py](run_comparison.py), [recovery_regression.py](recovery_regression.py).
- 소스 적용과 통합: [native.patch](native.patch), [install.py](install.py), [product_probe.cpp](product_probe.cpp), [cache_probe.cpp](cache_probe.cpp), [integration.py](integration.py).

`recovery_probe`는 **수정하지 않은 기준S**에 대해 연구 후보를 비교한다. 설치된 새 소스에는 `product_probe`와 `cache_probe`를 사용한다. 둘을 혼용하지 않는다. Linux 진단 컴파일은 [build.py](build.py)가 실제 의존성103개 또는110개와 바이너리 SHA를 기록한다.

[전수890](results/recovery-corpus.json) · [522배치/속도](results/recovery-matrix.json) · [144기존판정](results/recovery-historical-regression.json) · [35원본 설치 경로 일치](results/installation.json) · [runtime](results/legacy-runtime.json) · [실제 실행/증명서 복구 이력](results/execution-history/provenance-repair.json)

연구 브랜치 push와 매칭하는 Windows workflow는44개중0개다. 캐시 구분과 소스 설치·검산까지 완료했으며 Windows/game 빌드·패키징·ZIP·태그·dispatch는 실행하지 않았다.
