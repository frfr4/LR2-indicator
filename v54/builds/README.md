# v54 Windows 빌드 준비

2026-12-05 사용자가 "빌드 일단 먼저해서 올려줘"라고 명시적으로 지시했다.
기존 검산된 v54 계산을 그대로 Windows x64로 빌드하고 게시한다. 새 모형 적합이나
계산 계수 변경은 하지 않는다. `OpenLR2-radar-v54.yml`을 `.github/workflows`에 등록하고,
이번 전용 `build-v54-windows-20261205` 브랜치의 workflow/build-request 변경으로 시작했다.
빌드·검산·게시를 완료하고 빌드의 push 트리거를 제거했다. 이후 빌드는 다시 명시적 지시 범위를 따른다.

Windows의 native 카탈로그·캐시 검사와 완성 stage 검산을 모두 통과한 뒤
`package.py`가 154파일 ZIP, 최종 인수인계, SHA-256, `build-record.json`을 만든다.
게시 job은 아카이브를 다시 검증하고 `v54-20261205` Release로 올린다.
실제 실행은 [47518590031](https://github.com/frfr4/LR2-indicator/actions/runs/47518590031),
빌드 커밋은 `887dbc5cdfb09ecb27e23adefd4224066f28022e`다.
[Release](https://github.com/frfr4/LR2-indicator/releases/tag/v54-20261205)에 ZIP을 게시했다.
최종 ZIP은 13,313,402 bytes이며 SHA-256은
`2051a5bca283f485e051c820b81454395e920abc0a05671c72ce6fc096c94b6f`다.
[실제 Windows 검산 기록](results/windows-release.json)에는 native 증거·EXE SHA와
154파일의 개별 SHA를 보존했다. 공개 ZIP을 다시 내려받아 모두 대조했다.
게임 UI 실행·실제 플레이는 검증하지 않았다.

## 소스와 배포 입력

`v54/prepare.py`는 고정 upstream과 P payload에서 S를 복원한 뒤 **현재 체크아웃의 `v54/install.py`를 반드시 적용**한다. 설치 fingerprint와 실제 재계산 카탈로그의 manifest가 다르면 중단한다. S 전용 `near` 재치환은 하지 않는다. 그 이름 충돌은 v54 설치기가 처리한다.

```bash
python3 -BS v54/prepare.py /path/OpenLR2-upstream /path/new-game \
  --stage /path/new-stage
```

두 목적지는 기존에 없어야 하고 부모 디렉터리는 존재해야 한다. source 출력은 입력 저장소 밖이어야 한다. 모든 입력 검증과 임시 복원·설치를 마친 뒤 새 목적지를 만든다. `--stage`를 생략하면 게임 소스와 빌드 검산 도구만 준비한다. 실제 컴파일은 하지 않는다.

기본 입력은 다음과 같다.

- `v54/results/charts-v54.tsv.gz`
- `v54/results/catalog-manifest.json`
- stage 생성 시 `v54/인수인계.TXT`
- checksum이 고정된 `v53/builds/OpenLR2_v53S_Windows_x64.zip`

새 카탈로그와 manifest가 없으면 실패한다. S표를 새 이름으로 복사하는 경로는 없다. manifest는 `v54-timed-catalog-1` 형식으로 version, cache_table, catalog_file, rows, source_counts, gzip_sha256, tsv_sha256을 기록한다. 실제 압축/해제 hash와 15열·고유 MD5·유한 수치·전행 timed를 검사한다. 검산 행 수는 이 manifest에서 읽으며 이전 S의 6,238행이나 summary 3,598행을 요구하지 않는다.

기존 S ZIP의 game·hand tool·인수인계·S표 네 파일을 제외한 **150개 파일을 그대로 재사용**한다. source ZIP SHA-256은 `53df873f920b12c5a52a37f9a7619338042cab77f01e912932af46905ec2de9f`다. CMake 실행 전에 재사용 파일의 byte hash와 새 카탈로그를 확인할 수 있다. `game/v54-prepare.json`은 준비된 파일 지문과 새 모델명을 기록한다.

## 후속 Windows 실행의 검산

템플릿은 선택된 workflow revision인 `github.sha`를 소스 revision으로 고정한다. 과거 S 커밋을 checkout하지 않는다. 설치 후 다음 도구를 게임과 함께 컴파일하도록 준비한다.

- `OpenLR2V54Catalog --describe NEW_DIR`: 실제 `ChartCatalog`가 만든 SQLite schema가 manifest의 새 cache와 같은지 확인한다.
- `OpenLR2V54Catalog RADAR_DIR`: 새 timed 카탈로그 전행이 compiled runtime의 find/resolve·게이지 accessor·선택 통계와 일치하는지 확인한다.
- `OpenLR2V54CacheCheck`: S/SJ 구버전 score 거부·non7 유지·native 계산·재열기를 합성 BMS로 검사한다.
- `v54_verify_stage.py --complete`: x64 PE, 새 cache/TSV 실행 마커, 공통 150파일, 카탈로그·인수인계 hash와 최종 파일 구성을 검사한다.

Linux에서 준비하는 인수인계 임시 이름은 `handoff-v54.txt`다. Windows에서 최종 `인수인계.TXT`로 바꿔 이전 tar 이동의 한글 경로 문제를 피한다. 모든 검산을 통과한 뒤에만 템플릿의 최종 아티팩트 업로드 단계에 도달한다.

## 완료한 로컬 검산

[준비 검산 집계](results/preparation.json)는 동결된 최종 runtime과 새로 복원·설치한 source의 SHA가 같은지 확인했다. 실제 compiled catalog 도구가 **timed 2,640행·provisional 0행**을 모두 읽었으며, 이 중 선택 밀도는 2행에서 로컬 원본이 필요했다. 재사용 150파일은 원래 S ZIP과 바이트가 같았고, 새 표·임시 인수인계를 더한 준비 stage는 152파일이다. 기존 목적지로 다시 실행하면 중단하고 파일을 보존했다.

이 로컬 준비 기록은 변경 중 작업 트리를 사용했음을 `source_worktree_dirty=true`로 명시한다. 수학 source는 최종 설치 지문과 같으며, 향후 실제 workflow는 `--source-commit`으로 정확한 HEAD와 clean worktree를 준비 전후 검사한다. 인수인계 본문이 이후 갱신되면 실제 workflow의 새 stage에 그 커밋의 본문이 들어간다. 현재 집계는 해당 시점의 검산 스냅샷이고 Windows 실행 파일이나 ZIP의 완성 증거가 아니다.
