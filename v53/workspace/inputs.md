# S/U 재현 입력 복원

계산에 필요한 파일은 `entries.json`, `mapping.json`, `observations.zip`, `universe.tsv` 네 개다. 측정 원본을 보관한 경우 `artifacts/`에 `v52-measure-0.zip`부터 `3.zip`, `v52-training-0.zip`부터 `7.zip`까지 둔다. 검증은 Python 3.10 이상의 표준 라이브러리로 실행한다.

## 기존 자료 확인

저장소 루트에서 실행한다. `INPUTS`는 저장소 밖의 비공개 입력 폴더 절대 경로다. 기본 검사는 네 파일과 현재 보관 중인 측정 ZIP의 SHA-256을 대조한다.

```bash
python -S v53/workspace/verify_inputs.py "$INPUTS"
```

`--assemble`을 붙이면 고정된 ZIP 12개를 모두 확인하고 각각의 `features.tsv`만 읽는다. 원래 바이트로 정렬한 6,238행의 SHA-256을 대조한 뒤 `universe.tsv`가 없으면 같은 파일시스템에 생성한다. 기존 파일이 있으면 내용을 확인한다. 불일치하면 해당 파일을 보존하고 종료한다. 생성에는 하드 링크를 지원하는 파일시스템이 필요하다.

```bash
python -S v53/workspace/verify_inputs.py "$INPUTS" --assemble
```

## 원본이 필요한 경우

아래 명령은 Bash, GitHub CLI, curl, Python을 사용한다. 소유자만 읽을 수 있는 새 폴더를 Git 저장소 밖에 만든다. 기존 입력을 보유했다면 위 확인 절차부터 실행한다. 내려받기가 중단되어 불완전한 파일이 남으면 같은 파일명을 덮어쓰지 않고 새 폴더에서 재시도한다.

```bash
set -euo pipefail
set -C
umask 077
REPO=$(git rev-parse --show-toplevel)
PRIVATE=$(dirname "$REPO")/openlr2-private
mkdir -p "$PRIVATE"
INPUTS=$(mktemp -d "$PRIVATE/inputs-XXXXXXXX")
mkdir "$INPUTS/artifacts"

base=https://raw.githubusercontent.com/naktazdim/walkure-offline/3836d501cd05da8fd8fd4fdc1881b3115399c55b/assets/data
curl -fsSL "$base/recommendation-model-entries.json" > "$INPUTS/entries.json"
curl -fsSL "$base/recommendation-star-rating-mapping.json" > "$INPUTS/mapping.json"
api=repos/frfr4/LR2-indicator/actions/artifacts
gh api "$api/15201065522/zip" > "$INPUTS/observations.zip"
python -c 'import json,sys; print("\n".join("{id} {name}".format(**r) for r in json.load(open(sys.argv[1]))))' \
  "$REPO/v53/risk/results/source-artifacts.json" > "$INPUTS/artifact-list.txt"
while read -r id name; do
  gh api "$api/$id/zip" > "$INPUTS/artifacts/$name.zip"
done < "$INPUTS/artifact-list.txt"
python -S "$REPO/v53/workspace/verify_inputs.py" "$INPUTS" --assemble
```

GitHub CLI 경로의 아티팩트 다운로드가 차단되어도 연결된 GitHub의 워크플로 아티팩트 다운로드 기능으로 같은 ID의 ZIP을 얻을 수 있다. 이번 복원은 이 경로에서 받은 바이트를 검증했다. 압축을 해제했다 다시 묶으면 ZIP 자체의 SHA-256이 달라진다. 측정 ZIP의 ID와 SHA-256은 [측정 원본 목록](../risk/results/source-artifacts.json)에 있다. Walkure 입력의 고정 커밋과 BEST 원본이 만료된 경우의 추출 이력은 [연구 인수인계](../research/README.md)에 있다.

검증 후 네 파일을 별도 비공개 계산 폴더에 연결하고 그곳에서 고정 후보 재현을 실행한다. 원본 BMS, 개인 DB, BEST 원본, 플레이어별 지력, 보조 정답, 계산 중간 파일과 체크포인트는 계속 저장소 밖에 둔다. 작업 환경을 옮길 때는 사용자 전용 저장 공간에 백업하고 같은 명령으로 다시 검증한다. 공개 GitHub, 릴리스, 공개 공유 링크에 비공개 입력을 게시하지 않는다. [고정 후보 재현 절차](../generalize/인수인계.TXT)
