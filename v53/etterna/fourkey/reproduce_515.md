# Etterna 515와 527의 4키 재계산

Etterna v0.74.4의 MinaCalc 515와 v0.75.1의 MinaCalc 527에 같은 325개 4키 타건열을 입력했다. 각 차분에는 0.7배속부터 2.0배속까지 계산하는 공식 선곡 함수의 1.0배속 결과를 사용했다. 두 버전 모두 출력 인덱스 5가 JackSpeed, 6이 Chordjack이다. 차트키 324개에 고유 타건열이 325개 있으므로 조인은 차트키와 타건열 SHA-256을 함께 사용한다. [515 소스](https://github.com/etternagame/etterna/tree/b65660062ef2a23121e331c36e23c23a8f6eafaa/src/Etterna/MinaCalc) · [515 출력 순서](https://github.com/etternagame/etterna/blob/b65660062ef2a23121e331c36e23c23a8f6eafaa/src/Etterna/Models/NoteData/NoteDataStructures.h#L12-L23) · [515 결과 325행](native515.tsv) · [527 결과 325행](ratings.tsv)

| 두 버전의 비교 | 차분 수 |
|---|---:|
| 양쪽에서 Chordjack > JackSpeed | 263 |
| 양쪽에서 Chordjack < JackSpeed | 35 |
| 515에서 Chordjack > JackSpeed, 527에서 Chordjack < JackSpeed | 25 |
| 515에서 동점, 527에서 Chordjack < JackSpeed | 2 |

Chordjack ≥ 20, 두 점수 차이 ≥ 5, JackSpeed ≤ Chordjack × 0.8을 동시에 만족한 차분은 515에서 151개, 527에서 165개였다. 양쪽 모두 만족한 경우는 148개, 515에서만 3개, 527에서만 17개다. 예를 들어 Sendan Life (katagirl bootleg)은 Chordjack / JackSpeed가 515에서 24.6365 / 20.1800이고 527에서 25.2547 / 20.1800이다. 두 버전 모두 Chordjack이 높지만 조사 문턱을 넘는 쪽은 527이다.

Flurry of Sakura의 Chordjack / JackSpeed는 원본 타건열을 사용하면 515에서 26.3505 / 13.7000, 527에서 26.9863 / 13.7000이다. Prism의 같은 차분에 게시된 두 값은 21.6200 / 26.9011이다. Prism의 공개 밀리초 단위 건반 시작 시각으로도 첫 행을 0초로 맞춰 두 계산기를 다시 실행했다. 각각 26.3255 / 13.7000, 26.9863 / 13.7000으로 두 축의 순서는 유지됐다. Prism의 계산기 목록에는 `etterna-515`와 `prismcalc-2.2@0.4.0`이 표시되고 API 명세의 해당 경로 설명에는 MinaCalc 527이 적혀 있다. 관측한 차이를 특정 구현 변경이나 열 표기 오류로 확정할 근거는 없다. [Prism 차분별 실제 응답](https://prism.am/api/charts/e8998ae53cbd0984b13f7e47277f5f7fe7f8aaa0474e1abb1656ec4f296131a9/ratings?rate=1.0&calc=minacalc) · [Prism 계산기 목록](https://prism.am/api/ratings) · [Prism API 명세](https://prism.am/api/openapi.json)

## 재현

먼저 527 재현 문서의 소스 확보와 계산을 실행해 저장소 바깥 `$study_dir/scores/rows`에 타건열을 복구한다. 같은 셸에서 다음을 실행한다. [527 재현](REPRODUCE.md)

```sh
git clone --depth 1 --filter=blob:none --sparse --branch v0.74.4 \
    https://github.com/etternagame/etterna.git "$study_dir/etterna-515"
git -C "$study_dir/etterna-515" sparse-checkout set src/Etterna/MinaCalc src/Etterna/Models/NoteData
test "$(git -C "$study_dir/etterna-515" rev-parse HEAD)" = b65660062ef2a23121e331c36e23c23a8f6eafaa
python -BS "$code/native515.py" --source "$study_dir/etterna-515" \
    --rows "$study_dir/scores/rows" --workers 4 > "$study_dir/native515.tsv"
cmp "$study_dir/native515.tsv" "$code/native515.tsv"
```

`native515.py`는 경로와 바이트를 포함한 원본 소스 64개의 지문과 차분별 압축 해제 후 SHA-256을 확인한다. 단독 빌드에서는 디버그 설정 파일을 읽는 호출만 임시 번역 단위에서 전처리로 제외한다. `mina4.cpp`를 515 확인 옵션으로 컴파일하고 실행 시 `GetCalcVersion()`을 대조한다. 325개 전부 별도로 빌드한 두 실행에서 여덟 열이 출력 정밀도까지 일치했다. 개별 입력 파일과 계산용 실행 파일은 로컬 연구 폴더에 둔다.
