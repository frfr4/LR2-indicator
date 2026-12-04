# 4키 MinaCalc 실측 재현

Linux에서 프로젝트 저장소의 루트를 현재 작업 폴더로 둔다. 이 실행에는 C++20 컴파일러, Git, unzip, Python 가상환경을 쓴다. 계산기와 개인 원본·타건열은 저장소 밖에 둔다. 검산 환경은 GCC 14.2.0, Python 3.12.14, simfile 2.1.1이다.

```sh
repo=$(pwd -P)
code="$repo/v53/etterna/fourkey"
study_dir=$(mktemp -d)
python -m venv "$study_dir/venv"
"$study_dir/venv/bin/python" -m pip install 'setuptools==80.9.0' 'simfile==2.1.1'

mkdir "$study_dir/build"
(
  cd "$study_dir/build" || exit 1
  unzip -p "$repo/MinaCalc527_Addon.zip" MinaCalc527.patch > addon.patch
  git apply --whitespace=nowarn --include='dep/Etterna/*' addon.patch
  c++ -O2 -std=c++20 -include bit -DSTANDALONE_CALC -Idep/Etterna/MinaCalc \
    "$code/mina4.cpp" dep/Etterna/MinaCalc/MinaCalc.cpp -o "$study_dir/mina4"
)
python "$code/fetch_sources.py" "$study_dir/sources"
"$study_dir/venv/bin/python" "$code/collect.py" --sources-dir "$study_dir/sources" \
    --runner "$study_dir/mina4" --out "$study_dir/scores" --workers 4
python "$code/summarize.py" "$study_dir/scores/ratings.tsv" "$study_dir/ratings-public.tsv"
cmp "$study_dir/ratings-public.tsv" "$code/ratings.tsv"
```

`sources.json`의 5팩에서 SM 299개를 읽는다. `fetch_sources.py`는 ZIP 중앙 디렉터리와 멤버 SHA-256을 대조한다. 같은 곡 폴더에 SM이 있는 DWI 16개는 별도 파일 형식이다. 원본 전체·각 차분의 상대 타건 시각과 마스크는 개인 폴더에 보관한다. 실입력이 있는 차분 325개를 측정하며 `scores/empty.tsv`에 발음 행이 없는 Easy 차분 1개를 기록한다. 같은 Etterna 차트 키가 두 팩에서 나타나 고유 키는 324개다.

`collect.py`는 SM/SSC의 `dance-single`만 읽는다. 홀드·롤의 시작과 탭을 타건 마스크에 넣는다. 끝점은 제외하고 워프·페이크 구간과 곡/차분별 BPM·STOP·DELAY 정보를 반영한다. Etterna의 직렬화에 맞춰 각 행과 첫 판정 가능 행의 시각을 각각 float32로 변환한 뒤 차이를 float32로 저장한다. 차트 키는 각 판정 가능 행의 네 레인 노트 종류 및 Etterna식으로 정수화한 BPM에서 계산한다. 5팩의 실제 측정 행은 모두 48행/박 격자에 있었다. 단일 SM/SSC의 다른 4키 차분도 `--sources-dir` 대신 `--file 곡.sm`으로 시험할 수 있다. [Etterna의 NoteData 직렬화](https://github.com/etternagame/etterna/blob/2d706147cc4bcf95a8ceb24dc4f4129be207f803/src/Etterna/Models/NoteData/NoteData.cpp) · [Etterna의 chartkey 생성](https://github.com/etternagame/etterna/blob/2d706147cc4bcf95a8ceb24dc4f4129be207f803/src/Etterna/Models/StepsAndStyles/Steps.cpp) · [simfile](https://pypi.org/project/simfile/2.1.1/)

원본에 대한 8개 수치는 Etterna 527의 4키 선곡용 전체 배속 계산 중 1.0x 슬롯을 읽는다. `mina4 --direct`는 별도의 단독 1.0x 호출을 점검할 때만 쓴다. `mina4`는 헤더가 없는 두 열(초, 건반 마스크)을 표준 입력으로 받아 Overall, Stream, Jumpstream, Handstream, Stamina, JackSpeed, Chordjack, Technical 순으로 출력한다. 팩 페이지에 등재된 Overall과 같은 버전·처리 경로인지 개별적으로 확인해야 한다.

동봉 애드온의 SHA-256은 `faab67235cf964be84422795e52b2c18b24b602fc52725d2bc6383e284c3dd9c`이다. 사용한 Etterna 소스 72개를 원본 커밋과 대조했다. 차이는 `MinaCalc.cpp`에 단독 빌드용 전처리 조건을 추가해 디버그 전용 디스크 읽기를 제외한 두 줄이었다. 라이선스는 패치를 풀어 얻는 `dep/Etterna/LICENSE`에 있다. [Etterna 원본 커밋](https://github.com/etternagame/etterna/tree/2d706147cc4bcf95a8ceb24dc4f4129be207f803/src/Etterna/MinaCalc)

합성표와 공개 숫자의 재검산도 저장소 루트에서 실행한다.

```sh
python -BS "$code/controls.py" "$study_dir/mina4" > "$study_dir/controls.tsv"
cmp "$study_dir/controls.tsv" "$code/controls.tsv"
python -BS "$code/verify.py"
python -BS "$code/verify_eo.py" --online --cache "$study_dir/eo-cache"
```

4850 추가 대조는 [공식 배포 팩](https://etternaonline.com/packs/4850)의 ZIP 중 [extra4850.tsv](extra4850.tsv)의 `zip_member`와 SHA-256이 일치하는 원본을 사용한다. 최초 조사한 공식 곡 목록 16개 중 13곡에서 원본과 차트키를 연결해 17개 차분을 계산했다. 파일의 각 차트키를 `collect.py`의 판독과 `mina4`로 검산했다. 17개 전부 별도 판독 경로에서도 8축이 같았고, EO의 공개 Overall과 비교한 차이의 절댓값은 평균 0.284, 최대 1.727이었다. 팩 5개의 325개 분모에는 더하지 않는다.
