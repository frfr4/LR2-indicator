# 로컬 계산 환경 복원

기준 소스는 OpenLR2 `09b666a9595d81a1f13126bcf1c1850afa83381b`, 기존 측정·후보·평가의 고정점은 이 저장소의 `baea87e8f01c636ee8ae21d02297590e844baba1`이다. Windows 실플레이판과 계산 비교 기준은 S다. 최신 이어받기 쟁점은 [Qualia의 NOTES/DELAY 감사](../notesseparation/README.md)와 [인수인계](../notesseparation/인수인계.TXT)를 따른다. 설치·재현 명령은 Linux 또는 WSL의 Bash에서 실행한다.

## 공개 저장소와 계산 소스

아래 예시에서 `WORK`는 서로 다른 세션에서도 다시 열 수 있는 사용자 소유 폴더다. 비공개 입력과 계산은 `LR2-indicator` 밖에 둔다. 이미 보유한 사본은 먼저 `git status --short --branch`와 `git rev-parse HEAD`로 확인한다. 아래 복제 예시는 새 환경에 해당한다.

```bash
umask 077
WORK="$PWD"
REPO="$WORK/LR2-indicator"
git clone --single-branch --branch radar-v53-recovery-20261202 https://github.com/frfr4/LR2-indicator.git "$REPO"
cd "$REPO"
git ls-remote origin refs/heads/radar-v53-recovery-20261202
python -S v53/generalize/verify_u.py

git clone --no-checkout https://github.com/GOMazk/OpenLR2.git "$WORK/OpenLR2-base"
git fetch --no-tags origin ffbb09c0773a6a8c4cd2bdf2dc37091a458d31a2
python -B -S v53/workspace/restore_s.py "$WORK/OpenLR2-base" "$WORK/OpenLR2-S"
```

`restore_s.py`는 별도 디렉터리에서 지정한 upstream 커밋을 꺼낸 다음 P 워크플로가 고정한 `ffbb09c0`의 기존 패치와 v52 설치기를 읽는다. 이 브랜치의 v53C부터 L.2, M, N, O, P, Q, R, S까지 계산 소스를 순서대로 적용한다. 최종 캐시는 `radar_v53s_11f9f99114b3356a_chart`다. 기존 이름에 덮어쓰지 않으므로 대상이 이미 있다면 용도에 맞는 새 이름을 쓴다. 원본 소스, 공개 저장소, 생성한 계산 소스가 각자 구분된다. [기존 설치 순서](../../.github/workflows/OpenLR2-radar-v53p.yml)

## 계산용 Python

Python 3.12 환경에서 아래와 같이 계산 전용 가상환경을 만들 수 있다. S/U 검증은 이전 모듈을 통해 scikit-learn도 불러온다. 새 가상환경에서 실제 가져오기를 확인해 NumPy, SciPy, scikit-learn과 그 의존 버전을 고정했다. 휠 사본은 같은 Python ABI와 플랫폼에서 오프라인 재설치에 쓸 수 있다. [버전 목록](requirements.txt)

```bash
umask 077
PRIVATE="$WORK/openlr2-private"
mkdir -p "$PRIVATE"
python3.12 -m venv "$PRIVATE/python312"
source "$PRIVATE/python312/bin/activate"
python -m pip download --only-binary=:all: -r "$REPO/v53/workspace/requirements.txt" -d "$PRIVATE/wheels"
python -m pip install --no-index --find-links "$PRIVATE/wheels" -r "$REPO/v53/workspace/requirements.txt"
python -m pip check
```

## 이번 환경의 이식용 사본

`/workspace/work/openlr2-private/openlr2-v53-resume.tar.gz`는 소유자 전용 입력, 체크섬으로 확인한 준비 단계 중간 계산, 새 연구의 체크포인트 및 동결 가중치를 함께 담는다. 이번 사본은 112,966,418바이트이고 SHA-256은 `5e99de60e160dd156968d3765ab954d095b72b0770d418acfea3a87eee88361c`다. 같은 폴더에 검증용 .sha256 파일이 있다. 개인 PC로 옮길 때는 두 파일을 사용자 전용 공간에 두고 새 비공개 폴더로 푼다. 내부 검사는 `sha256sum -c CONTENTS.sha256`으로 실행한다. 저장소와 가상환경은 이 문서대로 별도 복원한다. 원자료 네 개만 필요한 경우 `openlr2-v53-inputs.tar.gz`도 있다.

## 비공개 입력과 독립 실행

측정 ZIP 12개, BEST ZIP, Walkure JSON 두 개를 복원한 다음 네 가지 계산 입력의 SHA-256을 확인한다. 장비·배치·재시도 이력이 없는 BEST는 차분별 검증에 사용한다. 클라우드에서 생성한 입력은 개인 PC와 자동 동기화되지 않으므로 장기 보관에는 이 디렉터리의 사용자 전용 사본이 필요하다. [입력 출처 및 조립 절차](inputs.md)

```bash
INPUTS="$WORK/openlr2-private/inputs"
RUNS="$WORK/openlr2-private/checkpoints"
python -B -S v53/workspace/verify_inputs.py "$INPUTS" --assemble
# 이 환경은 저장소의 dep/sqlite 헤더와 시스템의 버전 지정 라이브러리를 쓴다.
export SQLITE_LIB=-l:libsqlite3.so.0
python -B v53/workspace/replay.py "$INPUTS" "$WORK/OpenLR2-S" "$RUNS"
```

Python 3.12, NumPy 2.3.5, SciPy 1.17.0, Git, Bash, tar, unzip과 C++17을 사용했다. SQLite 개발 패키지가 있는 환경에서는 `SQLITE_LIB=-lsqlite3`도 가능하다. 계산기가 원래 Python 환경을 찾도록 `python` 실행 파일이 있는 환경에서 실행한다. 호스트 창과 분리하려면 위 마지막 명령을 `tmux`나 `nohup`에서 시작할 수 있다. 터미널에는 비공개 작업 폴더와 이번 `replay.log` 위치가 나온다. `tail -f`로 관측하고 중단 후에는 같은 명령으로 재실행한다.

실행기는 고정 커밋에서 매번 별도 소스 사본을 꺼낸다. 이 사본에만 공개표와 계수를 다시 쓴다. 네 원자료, S 헤더, 실행기, 도구 버전과 배속 모드로 작업 식별자를 만든다. 동시에 동일 작업을 실행하면 두 번째 프로세스는 종료한다. 입력 준비가 끝나면 시각·손동작·분할별 보조값 등 17개 중간 파일의 SHA-256을 기록하고 다음 실행 때 대조한다. 준비 도중 끊기면 준비 단계부터 다시 실행한다. 이후 단계가 끊기면 검증된 중간 파일로 U 재적합·C++ 검사·BEST 대조를 이어간다. 각 시도는 별도 폴더와 로그를 보존한다. 이 재적합과 누출 대조는 기존 후보 재현에 속한다.

기본 모드에서는 기존 원시 배속표의 해시를 검사한다. 같은 명령에 `--fresh-speed`를 붙이면 별도 작업 폴더에서 2,835개 실채보의 98·100·102%를 직접 계산한다. 이 실행기는 이전 18,000개 설정 탐색을 시작하지 않는다. 기존 장기 탐색의 회차별 체크포인트와 전체 재탐색 절차는 이전 작업에 보존되어 있다. [기존 회차별 재개와 고정 후보 절차](../generalize/인수인계.TXT)

[이번 원자료 재현 집계](reproduction.json)의 신규 탐색 횟수 0은 고정 S/U 재현만 센 값이다. 이번 종반 회복·보조값 신뢰도·CHORD 연구의 적합 횟수는 각 연구 문서에 따로 기록했다.

저장소의 한국어 작업일지와 최신 연구 인수인계에는 이번에 실행한 검사, 채택 판단과 다음 연구 조건을 남긴다. [작업일지](../../WORKLOG.md) · [최신 인수인계](인수인계.TXT)
