# v54 설치 소스와 캐시 검산

이 도구는 복원 S와 설치된 v54의 **실제 런타임 헤더**를 각각 컴파일한다. 연구 wrapper나 별도 점수 보정식을 사용하지 않는다. Windows 게임 빌드·패키징·워크플로 실행은 하지 않는다.

```bash
python3 -B v54/integration/verify.py \
  /path/OpenLR2-s /path/OpenLR2-v54 /path/private/integration-run \
  --cache-table radar_v54_FINGERPRINT_chart \
  --catalog-file charts-v54.tsv \
  --charts /path/private/charts
```

새 출력 폴더만 허용한다. 원본 파일 이름은 실제 내용의 MD5여야 하며 `.bms` 확장자를 사용한다. 개별 원본 지문·축 값·게이지 입력은 지정한 저장소 밖 폴더에 쓴다. 공개할 수 있는 `summary.json`에는 집계와 코드·입력 대장의 지문만 있다. 원곡 성능 평가나 실제 플레이 검증이 아닌 설치·상태·저장 경로 검산이다.

## 계산과 상태

`product_probe.cpp`는 원래 S와 v54에서 같은 차분·동일 MD5 seed를 사용한다. NOTES와 채택된 JACK 이외 여섯 축, 게이지 중립 동작 6개, R 입력 좌표와 비용, S 입력 163좌표 두 벌, 원시 게이지 경로, 반올림 전 EASY/HARD와 표시값을 직접 대조한다. 같은 측정 객체에서 점수·게이지를 다시 읽고, 새로 측정하며, 다른 차분을 계산한 뒤 돌아왔을 때도 동일해야 한다. 레이더 전용 입력 분리 여부를 최종 표시값만으로 추론하지 않는다.

일곱 합성은 단타·JS·HS·지속 JACK·혼합 CHORDJACK·쉼으로 분리된 HS/JACK·EASY 도달 불가 TOTAL을 포함한다. 선택한 실제 원본도 같은 경로로 검사한다. 이 입력은 의미 분류·절대 난도 정확도 검사의 대체물이 아니다.

## 저장 경로

`cache_probe.cpp`는 S만, SJ만, 둘 모두, 새 설치, 새 summary TSV, 새 timed TSV를 분리한다. S/SJ DB·TSV, v26/v40 파일에 고의로 다른 7키 점수를 넣는다. v54는 이 값을 확정 점수나 fallback으로 재사용해서는 안 된다. 현재 모델의 timed TSV만 신뢰하며 summary는 거부하거나 미확정으로 남겨 원본 계산을 거쳐야 한다. summary fixture에는 오래된 선택 통계도 넣어 재계산 이후 밀도가 낡은 값으로 남는 경로를 검사한다.

S의 5키와 SJ의 9키 값은 보존하며 현재 v54 DB의 14키 값이 옛 DB의 같은 값보다 우선해야 한다. 옛 DB 전체 행을 저장 전후 형식과 값까지 비교한다. 새 계산 직후 재선택, 별도 프로세스에서 원본 경로 없이 재열기, 새 7키행 1개 생성, 게이지 메타데이터와 EASY NULL 보존을 검사한다. 새 timed TSV로 이미 완결된 행은 중복 DB행을 요구하지 않는다.

`build.py`는 실제 컴파일 의존 파일과 실행 파일의 SHA-256을 남기고 빌드·검산 도중 소스가 바뀌면 중단한다. 각 실행의 `tools` 폴더에 실행 파일과 빌드 증거를 보존하므로 다음 실행이 앞 결과를 덮지 않는다. `--reuse-builds --tools /path/verified/tools`는 저장된 모든 의존 지문이 같을 때만 기존 진단 실행 파일을 허용한다.
