# 같은 차분을 Etterna와 Prism에서 대조한 결과

**Sendan Life (katagirl bootleg) Hard**는 세 계산 모두에서 Chordjack이 JackSpeed보다 높았다. 순정 MinaCalc 527에서 25.25 / 20.18, 순정 515에서 24.64 / 20.18, Prism에서 26.48 / 20.26이었다. 4키 원속의 4,287개 타건과 LN 해제를 대조했다. EtternaOnline(EO)은 기준 Overall과 차분 식별 정보를 제공한다. 표의 순정 축별 수치는 같은 원본을 받아 직접 계산했고 Prism 값은 해당 서버의 응답을 기록했다. [EO 차분](https://etternaonline.com/songs/146209/258773/1) · [Prism의 1.0배속 응답](https://prism.am/api/charts/d950b58894f8d1db86e697fd22fd4f7a264a5cf2a0471ccd782051efb372ad53/ratings?rate=1.0&calc=minacalc)

2026-12-04 KST에 EO 팩 3439와 4808에서 공개 차트키·4키·배속 1.0을 확인한 **113차분 전체**를 Prism에 연결했다. 먼저 팩 ID와 제목·난도명을 대응시켰고, Prism의 차분 JSON에서 `confidence=verified`인 동일 EO 팩 출처를 확인했다. Prism의 지표는 이 조회에서 `calculator=etterna-515`, `version=prismcalc-2.2@0.4.0`로 반환됐다. 순정 515는 같은 입력을 별도 빌드로 다시 계산했다. [113차분 대조표](prism.tsv) · [EO 식별 정보](eo.tsv) · [Prism API 명세](https://prism.am/dev/online/charts/)

| Chordjack과 JackSpeed의 순서 | 3439 | 4808 | 합계 |
|---|---:|---:|---:|
| 순정 527과 Prism 모두 Chordjack이 높음 | 64 | 1 | 65 |
| 순정 527에서는 Chordjack, Prism에서는 JackSpeed가 높음 | 26 | 13 | 39 |
| 두 계산 모두 JackSpeed가 높음 | 1 | 0 | 1 |
| 양쪽 노트 수가 달라 비교에서 제외 | 8 | 0 | 8 |

노트 대응에 성공한 105차분에서 순정 515와 527은 모두 같은 우세 축을 냈다. Prism과 순정 515는 이 중 66차분에서 같은 방향을 냈다. **Flurry of Sakura Hard**는 순정 527에서 26.99 / 13.70, 순정 515에서 26.35 / 13.70이었고 Prism에서는 21.62 / 26.90이었다. 이 대조에서 세 계산의 이름과 버전을 유지해야 수치를 재현할 수 있다. [EO 차분](https://etternaonline.com/songs/146286/258852/1) · [Prism 응답](https://prism.am/api/charts/e8998ae53cbd0984b13f7e47277f5f7fe7f8aaa0474e1abb1656ec4f296131a9/ratings?rate=1.0&calc=minacalc)

527과 Prism 양쪽에서 Chordjack 우세 폭이 5점 이상인 세 차분은 Sendan Life, Scarlet Rose, [FINAL] Fantastic Saint였다. 두 점수 순서는 아래에서 CJ / JackSpeed다. 세 번째 기준인 저 JackSpeed 비율까지 함께 쓰면 결과가 달라진다. CJ ≥ 20, CJ − JackSpeed ≥ 5, JackSpeed ≤ 0.8 × CJ를 모두 충족한 차분은 527에서 45개, Prism에서 2개였고 양쪽 조건이 모두 맞은 차분은 Sendan Life 1개였다.

| 차분 | 순정 527 | 순정 515 | Prism |
|---|---:|---:|---:|
| Sendan Life (katagirl bootleg) Hard | 25.25 / 20.18 | 24.64 / 20.18 | 26.48 / 20.26 |
| Scarlet Rose | 30.55 / 23.70 | 30.71 / 23.70 | 31.88 / 26.66 |
| [FINAL] Fantastic Saint | 30.68 / 24.66 | 32.28 / 24.66 | 35.61 / 24.82 |

## 원본 검산과 재현

`source_notes`와 `prism_notes`는 각 레인의 타건 횟수다. LN 한 개는 타건 한 개로 세고 해제시각을 별도로 대조한다. 각 레인에서 시간순으로 모든 일반음·LN의 위치, 종류, 시작·끝을 짝지었다. `clock_span_ms`는 짝지은 모든 시작·끝의 **원본 시각 − Prism 시각** 중 최댓값에서 최솟값을 뺀 값이다. 고정 오프셋을 허용하고 오프셋이 곡 도중 달라지는지 검사한다. 노트 수·레인·종류가 일치하고 차이 폭이 2.001ms 이하일 때만 `verified`로 판정했다. Prism의 시각은 정수 밀리초다. 통과한 105개의 최대 차이 폭은 1.198ms였다.

`count_mismatch`는 Prism 쪽 타건 수가 더 적었던 8차분이다. 차이는 Feast of Absurdity 1개, Kakushinteki*Metamaruphose! 21개, Cutening 3개, Axeria 7개, Baby→Lady LOVE 3개, QZKago Requiem 31개, TIT FOR TAT 3개, Inaiinai Izonshou 1개였다. 해당 차분의 서버 응답과 원본 수치는 대조표에 보존했고, 순서 통계에서는 제외했다. 게시한 두 응답 지문은 당일 원본 바이트의 SHA-256이다. Prism의 노트 해시와 EO 차트키는 서로 다른 계산을 사용한다.

공개 집계는 저장소 루트에서 검산할 수 있다.

```sh
python -BS v53/etterna/fourkey/verify_prism.py
```

원본을 복원한 후 다음 명령으로 해당 차분의 Prism 출처·계산기 버전·축별 수치를 받고, 모든 노트와 LN을 다시 대조할 수 있다. `/path/to/simfiles`에는 SMO 팩 번호별 원본을 두고, 검산에 사용할 Python 환경에는 `simfile` 모듈을 설치한다. `--chart-id`를 생략하면 113차분을 검사한다. 보존해 둔 API 응답 폴더는 `--cache`로 지정할 수 있다. 이 경우 파일명은 각각 `{prism_note_hash}.json`과 `{prism_note_hash}-notes.json`이다. [원본 복구 절차](REPRODUCE.md)

```sh
python v53/etterna/fourkey/verify_prism.py --sources /path/to/simfiles --chart-id 258773
```

원본 노트 대조를 통과한 105차분에서는 Prism API가 제공하는 타건 시각 자체를 순정 515에 넣어 한 번 더 계산했다. 각 시각의 건반을 마스크로 묶고 첫 입력 시각을 0초로 옮겨 선곡 MSD의 1.0배를 꺼냈다. 차분마다 순정·Prism의 여덟 수치를 각각 정렬해 대응 위치의 절대차 중 최대를 취하면 0.4475~8.2935점이었다. 105개 모두에서 단순한 열 이름 교환으로는 수치를 재현할 수 없었다. [원본 응답 지문과 차분별 차이](prism-ms515.tsv)
