# 공개 7키 리플레이 한 건의 원본 대조

BmsReplayViewer 배포자가 검증용으로 공개한 **beatoraja 0.8.8 NORMAL 리플레이 한 건**에서 실제 입력 파일을 파싱했다. 배포 문서는 신형 BRD를 실물 리플레이라고 명시한다. 문서의 이벤트 수·키다운 수·시드가 파일과 일치한다. 합성 대조는 사용하지 않았다. 사람의 수동 연주 여부를 독립적으로 인증할 자료는 없다. [공개 샘플 폴더](https://github.com/chuang1213/BmsReplayViewer/tree/68b96351eeac89af201a89bd21b9cc131b37eaaf/testfiles/sp) · [배포자의 검산 기록](https://github.com/chuang1213/BmsReplayViewer/blob/68b96351eeac89af201a89bd21b9cc131b37eaaf/archive.md#L390-L398)

동봉된 BME는 Git의 LF 개행 상태에서 리플레이 본문의 SHA-256과 다르다. Windows CRLF로 개행만 복원하자 본문 SHA-256 및 기존 7키 원본의 MD5가 모두 일치했다. 복원된 파일과 기존 **6,420개 중 한 차분**은 바이트 단위로도 같다. 외부 768개에는 포함되지 않는다. 이는 이미 보유한 차분에 처음 연결한 키 입력 관측 한 건이다.

| 확인한 항목 | 결과 |
|---|---|
| S 파서 판독 | 7키, 전체 판정 타격 2,252개 |
| 입력 로그 | 누름 2,256회, 해제 2,256회, 논리 입력 채널 8개 |
| 시간 | 첫 입력에서 마지막 입력까지 141.510342초 |
| 배치 | 배포자가 NORMAL로 표기. 명시된 셔플 순열이 없고 누락된 RANDOM 옵션의 공식 기본값은 0 |
| 장비·운지 | 실제 키보드·비트콘, 물리 키 배치와 손가락 배정 미상 |

키 입력은 BRD의 압축된 `keyinput`을 해제하고 9바이트 단위로 읽었다. 1바이트 부호가 누름과 해제를 구별하고, 나머지 8바이트는 little-endian 마이크로초 시각이다. 파일의 `hispeed`는 표시 스크롤 설정이다. 오디오 배속·피치와 판정 오프셋의 확정값은 확보하지 못했다. [beatoraja의 리플레이 형식](https://github.com/exch-bms2/beatoraja/blob/cdd5ffaaef52ca228b01f1b7af2adbf7c4a4a66a/src/bms/player/beatoraja/ReplayData.java#L151-L192)

원속 시계와 오프셋 0을 가정해 양쪽 이웃이 같은 레인에서 240ms 이상 떨어진 건반음만 골랐다. 그 1,316개 중 1,311개에서 원본 타건 ±120ms 안에 같은 논리 키의 누름이 하나 있었다. 입력에서 원본 시각을 뺀 중앙값은 +1.73ms, 시간순 처음과 마지막 사분위의 중앙값은 +2.52ms와 +2.48ms였다. 원속 시계와의 대응을 지지하는 진단이다. 게임 판정 창, 오프셋 또는 실제 실수 횟수를 재구성한 값은 아니다. 특히 나머지 다섯 건에 미스 표식을 붙일 수 없다. BRD 본문에는 노트별 판정 등급이 없고, 동봉 결과 화면만으로 특정 마디의 실수를 판정할 수도 없다.

공개한 것은 집계와 검산 코드다. 리플레이 원문, 소스 채보, 이미지와 시각별 대응표는 비공개 `fingerqueue-evidence-20261204`에 보관한다. 적합·선발·보호 결과 조정은 0회다. 다음 명령은 고정 커밋의 공개 샘플만 사용한다.

```sh
python -BS v53/tabletransfer/fingerqueue/replay/verify.py "$PRIVATE" --out /tmp/openlr2-replay.json
cmp /tmp/openlr2-replay.json v53/tabletransfer/fingerqueue/replay/result.json
```
