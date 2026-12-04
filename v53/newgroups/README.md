# 독립 원곡군 확보 조사 · 2026-12-04 KST

Walkure Offline 공개 기준표에 있는 1,252개 차분의 MD5를 v53S 카탈로그 6,238개의 MD5와 대조했다. **1,252개 전부 기존 카탈로그에 있었다.** EASY와 HARD가 모두 있는 1,236개, EASY만 있는 13개, 두 값이 모두 없는 3개가 포함됐다. 별도로 실린 코스 12개는 제외했다. 이번 조사에서 신규 독립 평가에 편입한 원곡군과 실제 원본 채보 다운로드는 0개다.

확인 당시 Walkure 저장소의 기본 브랜치 HEAD는 프로젝트가 이전에 사용한 `3836d501cd05da8fd8fd4fdc1881b3115399c55b`였다. 배포자는 별도 명시가 없는 앱 동봉 데이터에 MIT 라이선스를 적용한다. 이 자료는 공개 기준값과 MD5를 제공한다. 채보 원본의 사용 조건은 해당 채보의 배포처에서 별도로 확인해야 한다. [고정 데이터 원본](https://github.com/naktazdim/walkure-offline/blob/3836d501cd05da8fd8fd4fdc1881b3115399c55b/assets/data/recommendation-model-entries.json) · [배포 조건](https://github.com/naktazdim/walkure-offline/blob/3836d501cd05da8fd8fd4fdc1881b3115399c55b/README.md)

BMS-IR도 조사했다. 운영 문서는 기존 호환 리커맨드에서 Walkure 기반 고정 모델을 사용한다고 설명한다. 운영 공지는 ★와 ★+, SV, NG+ 등의 통합 지표를 구분한다. 다른 표의 수치가 Walkure EASY·HARD와 같은 척도의 독립 실측 정답인지는 확인되지 않았다. 이 조사로 모든 외부 데이터의 존재 여부를 판단할 수는 없다. [BMS-IR 계산 설명](https://www.bms-ir.org/new/wiki?id=28) · [BMS-IR 운영 공지](https://www.bms-ir.org/)

## 재현

프로젝트의 검증된 `entries.json`을 사용해 저장소 루트에서 실행한다. 두 입력의 해시, 중복 차분, 코스 개수와 교집합을 확인한다. 이 스냅샷은 차분 식별자 단계에서 후보가 모두 제외되므로 별칭·차분·원곡군을 추가로 묶어도 신규 후보가 생길 수 없다.

```sh
python -S v53/newgroups/check_walkure.py /path/to/private/inputs/entries.json
```
