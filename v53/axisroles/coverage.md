# 동결 뒤 확인한 외부 원본 6개와 CHORD 구절

2026-12-04 KST. 공개 배포 ZIP 6개에서 7키 원본 6개를 받아 Getaji 원문 목록의 **MD5와 SHA-256을 모두 검증**했다. 여섯 차분의 MD5는 기존 6,238개 카탈로그 밖에 있다. 알려진 원곡군 중복이 없는 차분은 4개, 유사 제목으로 보류한 차분은 1개, 기존 원곡의 새 차분은 1개다. 외부 해설과 실제 입력이 일치하는 전건반 32연타 구절 1개를 확보했다. 새 원곡군의 **전곡 CHORD 주축 정답**이나 새 공식 EASY/HARD 값은 이번에 확보하지 못했다.

## 보유 자료의 빈자리

기존 카탈로그 중 실제 시각이 없는 3,403개에는 전문표 NOTES 971, DELAY 210, JACK 101, SCRATCH 1, CHORD 0개의 차분이 있었다. 이 중 이미 시각이 있는 원곡군을 통째로 빼면 1,992차분·1,499곡군이 남는다. 원래 개발 분류가 1,773차분·1,316곡군, 과거 홀드아웃이 219차분·183곡군이다. 219개에는 보존된 단독·복수 전문표와 개별 해설의 6주축 양성이 모두 없었다. 기존 CHORD 대조 8개는 전부 실제 시각이 있는 예약 곡군에 속한다. [기존 표의 구성](../research/cohort.py)

기존 출처를 다시 읽어 Getaji 9,003행과 Mochi 1,086행의 SHA-256이 보존본과 같은지 확인했다. Getaji는 8,962개 고유 MD5 중 카탈로그와 1,296개가 겹치고, 이 중 712개는 타건 시각이 없었다. Mochi는 426개가 겹치고 276개는 시각이 없었다. 여러 표에 함께 나오는 MD5를 더하지 않았다. 「縦連」「同時押し」라는 별개 언급이나 「腕ガチ」를 CHORD 단독 정답으로 바꾸지 않았다. [소스·해시 기록](../compound/sources.json) · [Getaji 목록](https://getaji-bms-library.pages.dev/table_data.json) · [Mochi 목록](https://raw.githubusercontent.com/mochibms/oraja_difficulty_table/main/SP_BMS/data.json)

## 새 원본과 전곡 계산

두 외부 목록에서 카탈로그 MD5 및 1차 제목 별칭을 제외하고, 연타·스크래치·변속을 명시한 해설과 제작자·이벤트 측의 직접 다운로드 주소가 함께 있는 GitHub Pages 배포 파일을 확인했다. 미러 경로를 제외한 이 제한 검색에서 Getaji 6개, Mochi 0개가 남았다. 원본 헤더와 채널은 여섯 파일 모두 1P의 일곱 건반을 실제 사용했고 `#RANDOM` 분기가 없었다. 제작자·이벤트 측이 제공한 링크에서 로컬 판독에 필요한 차분만 보관했다. 원본 재배포를 허용하는 공통 라이선스는 확인하지 못했고 공개 결과에는 원본을 싣지 않았다.

다음은 실제 카탈로그의 S 첫 계산·캐시 재시작과 동결한 293회차 후보의 전곡 계산이다. 숫자는 JACK / CHORD 순이다. 출처는 곡 전체 최고축을 일률적으로 지정하지 않았으므로 표의 값만으로 적중률이나 정확도 개선을 계산하지 않았다.

| 새 차분 | Getaji가 언급한 동작 중 일부 | S | 동결 후보 | 원곡군 확인과 배포처 |
| --- | --- | ---: | ---: | --- |
| SUGARPOT [Musical Sweets] | 가치오시·연속 스크래치 복합 | 885.33 / 755.64 | 891.86 / 765.73 | 겹침 미발견 · [차분](https://fsrs.github.io/sabun/M-SPIN/SUGARPOT_MS.zip) |
| Piano Battle [Let's Battle!] | 난타·고속 계단·변속 | 314.30 / 253.34 | 315.48 / 271.99 | 겹침 미발견 · [차분](https://darksabun.github.io/event/irbattle/sabun/B26_Piano_Battle_parksu.zip) |
| Little Snowizard -IR- | 변속 | 540.96 / 195.08 | 543.52 / 200.05 | 겹침 미발견 · [차분](https://darksabun.github.io/event/irbattle/sabun/B13_Little_Snowizard_parksu.zip) |
| Clear stream in a distorted world ^ ^ | 난타·짧은 재타·국소 난점 | 911.33 / 770.64 | 916.15 / 775.90 | 겹침 미발견 · [차분](https://fsrs.github.io/sabun/M-SPIN/clearstream_7k_23.zip) |
| Lieselotte et le Sanctuaire des Etoiles | 난타·짧은 재타·가치오시·LN | 859.74 / 696.09 | 865.46 / 709.68 | 기존 Lieselotte와 유사명, 보류 · [차분](https://sayakaisbaka.github.io/table/sabun/lieselotte_7infini.zip) |
| Merry Christmas Mr.bc1ca44417f901c08bf0345e4b40d0cd | 전건반 32연타·JACK·DELAY | 1154.38 / 1055.31 | 1158.98 / 1061.95 | 기존 원곡 · [차분](https://trfce.github.io/sabun/mcml_md5+.zip) |

현재와 과거 제목 목록에 저장소의 NFKC·난이도 접미사 처리 및 제목별 별칭을 적용했다. BMS 원본 헤더, 유사명과 두 외부 목록에서 확인되는 원곡 배포 주소도 대조했다. Merry Christmas의 원본 배포 주소는 기존 Mr.Lawrence, Mr.butanic, Mr.ABCD, Mr.DO 네 차분의 주소와 일치했다. 제목만 비교했다면 이 새 차분을 새 원곡으로 잘못 셌을 것이다. 네 개의 겹침 미발견 사례에도 알려지지 않은 별칭·리믹스 가능성은 남는다.

## 사람이 언급한 구절의 격리 검산

Getaji가 Merry Christmas 차분에서 명시한 「16分全押し32連打」를 검사했다. 실제 건반 시각의 첫 입력을 0초로 두면 82.758621~85.965517초에 7개 건반이 모두 눌린 행이 정확히 32번 연속했다. 같은 32개 시각·같은 TOTAL을 쓰고 건반 마스크만 바꾼 두 합성 대조를 추가했다. 건반 수는 각 대조의 동작에 따라 달라진다.

| 32행에 사용한 건반 | S JACK | S CHORD | 동결 후보 JACK | 동결 후보 CHORD |
| --- | ---: | ---: | ---: | ---: |
| 실제 7건반 화음의 반복 | 0 | 440.39 | 0 | 440.39 |
| 같은 단일 건반 반복 | 161.88 | 0 | 161.88 | 0 |
| 공통 없는 4건반·3건반 화음 교대 | 0 | 0 | 0 | 39.82 |

실제 구절에서는 S와 후보 모두 고정 화음의 반복을 CHORD로 읽었다. 신규 동작 비용의 차이는 세 번째 합성 대조에서 발생했다. 전곡에는 다른 구절의 동작도 포함되어 두 계산 모두 JACK이 더 높았다. 이 한 차분으로 전곡 주축의 정오나 절대점의 체감 정확도를 판정하지 않았다. [실제 S 시계·동결 가격을 사용한 구절 판독기](coverage_probe.cpp)

| 차분 MD5 | 원본 SHA-256 |
| --- | --- |
| `099452c68e15c55250362d1106e54cc7` | `a240ca4652b72fd6b4b170a953fce826e83a3dd08fcb654c9a9477d1419fe537` |
| `2cfec0e81eea7e01d8d3cbbeeb4cb48f` | `7daa678676a9e66a13cdc5916aa00859ba13d9b948e9f1e65f897df668fb383f` |
| `2ee67482971d5bf05918d69546bed5d5` | `73cd5b2076ac7fb5e08126c57696aec7d0befb546651185087fe65c97901783f` |
| `741aaa9361f50821d1859c3dfef02606` | `b247116fcc0ef5271d2c5bf6bd27c86413ff9cf88b09e9f1c35ee32528b353b3` |
| `9b3e3ce71f44cee0564439245dae4376` | `270b58b36c3610f453427c48c867122d5aded947f270bb2f57d7f7130e7479ef` |
| `e6d353dd63eed57e25bc70a30a55a331` | `e3d19c96d59d9bcfa4b615b534cae538d6a88c8ff6a4ebe56a11b0fe4ed6ea8a` |


[동결한 가격과 차분·장비 집계식](result.json)의 `frozen.choice.p.moment`, `frozen.choice.p.power`, `frozen.prices` 다섯 수를 차례대로 `coverage_probe`에 넘긴 뒤 원본 BMS 경로를 지정하면 전곡 및 구절 표를 다시 계산한다. 컴파일 옵션은 [레이더 연구 재현 절차](README.md)와 같다. 비공개 `coverage/sources.json`에는 원본·배포 URL과 ZIP 해시도 있다.
