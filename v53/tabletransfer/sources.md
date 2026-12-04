# 난이도표의 출처와 원본 채보 검증

2026년 12월 4일 15:07 KST에 동일 입력을 다시 내려받아 체크섬을 확인했다. 원본 페이지와 헤더, 참조하는 JSON, 최초 수신 시각과 SHA-256을 비공개 입력 폴더에 보존했다. RAW 자료 전체를 재배포하지 않고 URL·버전·행 수·등급별 수와 체크섬을 남겼다. [스냅샷 명세](results/sources.json)

| 표 | 차분 | 기존 시각 2,835개와 교집합 | 기존 시각 밖 | 수집 근거 |
|---|---:|---:|---:|---|
| Satellite | 2,584 | 448 | 2,136 | [공식 페이지](https://stellabms.xyz/sl/table.html)의 bmstable 헤더가 지정한 score.json |
| Stella | 2,447 | 1,089 | 1,358 | [공식 페이지](https://stellabms.xyz/st/table.html)의 bmstable 헤더가 지정한 score.json |
| 発狂BMS難易度表 | 1,035 | 1,035 | 0 | [GENOCIDE 공식 페이지](https://nekokan.dyndns.info/~lobsak/genocide/insane.html)의 LR2 차분 ID·등급과 [고정 보관본](https://github.com/darksabun/darksabun.github.io/blob/8e7f5e49207ee49326c0d3dc75a246506bffb48e/docs/table/archive/insane1/data.json)의 ID·등급이 1,035개 전부 일치 |
| 第三期Overjoy | 413 | 317 | 96 | [공식 페이지](https://rattoto10.jounin.jp/table_overjoy.html)가 지정한 overjoy_header.json → overjoy_score.json |

네 표를 합쳐 중복을 제거한 뒤 6,350개 차분이 남는다. 이전 실측과 겹치는 2,765개, 나머지 3,585개다. ★·★★·sl·st의 등급은 각 표 안에서 순서를 나타낸다. 이 문서의 원본 수는 파일 내용의 해시 대조 건수다. S 디코더 지원 여부와 피처 추출 성공은 네이티브 검사에서 따로 기록한다. 표에 든 횟수나 실측 자료에 추가된 횟수로 새로운 원곡군 수를 산정하지 않는다.

発狂 본가 HTML에는 모든 행의 원본 MD5 열이 없다. 그래서 1,035개 행 각각에 대해 LR2의 차분 식별자와 등급의 쌍이 두 자료에서 고유하고 전체 집합도 완전히 일치하는지 확인한 뒤 보관본의 MD5를 사용했다. S에서 이미 측정했던 1,035개 원본이 모두 여기에 연결됐다. 第三期Overjoy와 과거의 Overjoy 표를 합치지 않았다.

## 원본 전수 확인

6,350개 차분 전체에서 원본 BMS의 MD5가 일치했다. 합계 502,264,862바이트다. 공식 SHA-256이 있는 Satellite와 Stella 5,031개에서는 두 번째 해시도 모두 일치했다. 15:15 KST에 정렬된 파일별 SHA-256 명세를 다시 읽어 6,350개 전부를 확인했다. Stella 11의 38개, 12의 21개와 日溜りの街의 HELL·GOD·BMS MASTER 세 차분도 포함된다. [표·등급별 전체 집계](results/raw-inventory.json)

발광 표를 반영하는 도중 수집기를 중단했다가 다시 실행했다. 확인된 3,571개를 재사용하고 나머지 2,779개를 이어받았다. 최종 출처 기록에는 MD5 중복과 미확보 차분이 없다. 입력 3,585개가 추가됐어도 그 전부를 새 원곡군이나 학습 회차로 셀 수 없다. 원곡군 분할은 차분·원본 배포처와 오디오 식별 정보를 따르는 별도 절차에서 확인한다.

## 복구 및 검산

Linux, Python 3.12와 기존 연구 환경의 NumPy를 사용한다. `PRIVATE`는 이 연구를 위한 Git 밖 폴더, `OLD`는 기존 2,835개 원본을 확인해 둔 비공개 폴더다. `sources.py`가 스냅샷을 저장할 때 기존 바이트가 다르면 중단하므로 다른 시점 자료는 새 폴더에서 확보한다.

```bash
set -eu
umask 077
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
cd "$REPO/v53/tabletransfer"
python sources.py "$PRIVATE"
python sources.py "$PRIVATE" --verify results/sources.json
python collect_charts.py "$PRIVATE" "$OLD"
python collect_charts.py "$PRIVATE" "$OLD" --audit
```

공개 표 SHA-256을 제공한 Satellite와 Stella는 모든 차분에서 원본 MD5와 그 SHA-256을 함께 확인한다. 다른 두 표에서는 원본 MD5를 검사한 뒤 계산한 SHA-256을 고정한다. 수집기는 보관 중인 MD5와 일치한 기존 원본을 먼저 재사용하고, 필요한 차분 원문을 프로젝트가 사용해 온 공개 Score Viewer에서 읽는다. 사용할 배치나 개인 기록은 조회하지 않는다. [표 수집과 검증](sources.py) · [차분 수집과 검증](collect_charts.py)

비공개 `chart-manifest.jsonl`에는 MD5·SHA-256·바이트 수·조회 시각·출처 또는 실패 상태가 있다. `charts/<MD5>.bms`에 검증한 원문만 작성하고 같은 파일을 교체하지 않는다. 완료 시 `--audit`는 파일을 다시 읽어 체크섬과 출처를 확인하고, 비공개 `chart-SHA256SUMS`를 만든다. 원본이 남아 있다면 재개 명령은 검증된 파일부터 재사용한다. 음원·영상·전체 곡 패키지는 수집하지 않는다.
