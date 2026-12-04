# Etterna 원생 4키에서 찾은 테크잭 비교곡

4키 차분의 **Chordjack은 높고 JackSpeed는 낮은 사례**를 찾아 실제 화음열을 대조했다. 원속 1.0배에서 Chordjack ≥20, Chordjack−JackSpeed ≥5, JackSpeed ≤ Chordjack의 80%를 검색 조건으로 정했다. 이 경계는 이 표의 사례를 찾을 때만 쓴다. 7키 MinaCalc·BMS의 4키 투영·플레이어별 SSR은 제외했다.

아래 값은 원본 4키 타건에서 직접 재계산한 **MinaCalc 527의 차분 MSD**다. 링크는 같은 차트키의 공식 페이지다. 공식 API에서 확인한 4키·차트키·1.0배 등록·Overall은 [공식 대조표](eo.tsv)에 별도로 담았다. EO Overall과 로컬 Overall은 차이가 있으므로 그 두 값도 구분한다. JackSpeed와 Jumpstream은 서로 다른 열이다. Overall을 빼고 나머지 일곱 지력에서 순위를 센다.

| 차분 | Chordjack | JackSpeed | 차이 | CJ 순위 | 공식 차분 |
|---|---:|---:|---:|---:|---|
| Totally bounded · Hard | 26.07 | 12.82 | 13.25 | 1 | [해당 차분](https://etternaonline.com/songs/203887/356652/1) |
| Flurry of Sakura · Hard | 26.99 | 13.70 | 13.29 | 1 | [해당 차분](https://etternaonline.com/songs/146286/258852/1) |
| Fuzzy Future · Hard | 29.71 | 17.62 | 12.09 | 1 | [해당 차분](https://etternaonline.com/songs/146304/258870/1) |
| Deep in Abyss · Hard | 26.54 | 15.14 | 11.40 | 1 | [해당 차분](https://etternaonline.com/songs/146212/258776/1) |
| Heart of Marionette · Hard | 28.81 | 17.62 | 11.19 | 1 | [해당 차분](https://etternaonline.com/songs/203883/356648/1) |
| Iridescent Gazer · Hard | 25.53 | 15.54 | 9.99 | 1 | [해당 차분](https://etternaonline.com/songs/203880/356645/1) |

별도 4850 팩의 **antilife · Beginner**에서는 Chordjack 24.06, JackSpeed 36.09로 방향이 뒤집힌다. 같은 이름의 Easy가 따로 있다. 요약의 행 선택과 URL은 차분 ID를 기준으로 했다. [antilife 해당 차분](https://etternaonline.com/songs/205189/359079) · [4850의 확인된 17차분](extra4850.tsv)

## 손이 실제로 하는 일

숫자는 왼쪽에서 1~4번 레인이다. 대괄호 하나가 같은 시각에 누르는 한 그립이다. 시각은 MinaCalc와 같이 차분의 판정 가능한 첫 비어 있지 않은 행을 0초로 맞췄다.

- **Fuzzy Future** 11.793~12.207초에 약 103.45ms 간격으로 `[34] → [24] → [12] → [14] → [24]`를 친다. 두 행 사이에 재타하는 건반이 **4 → 2 → 1 → 4**로 넘어간다. 4키 기준으로 왼손/오른손의 역할도 바뀐다. 전곡의 인접 동시치기 1,774쌍 중 1,719쌍은 그립이 바뀌면서 건반을 공유했고, 같은 그립을 다시 치는 쌍은 6개였다.
- **Flurry of Sakura** 15.315~15.734초에 약 104.90ms 간격으로 `[24] → [34] → [123] → [24] → [134]`를 친다. 이어서 재타할 건반은 **4 → 3 → 2 → 4**다. 인접 동시치기 355쌍 중 바뀐 그립에서 건반을 공유한 쌍은 299개, 그대로 되친 쌍은 0개다.
- **Totally bounded** 14.392~14.806초에 `[24] → [34] → [124] → [23] → [34]`가 나온다. 4번을 세 번 치는 사이에 동반 건반을 교체한 뒤 2번, 3번으로 재타가 이동한다. 전곡의 인접 동시치기 550쌍 중 움직이며 겹친 쌍은 405개, 고정 그립은 11개다.
- **antilife · Beginner** 59.639~60.723초에는 같은 `[134]`가 약 90.36ms마다 **13타** 이어진다. 인접 동시치기 276쌍 중 고정 그립은 198개, 바뀐 그립에서 건반을 공유한 쌍은 63개다.

[전체 타건 통계와 5행 예시](ratings.tsv)에서 `chord_pairs`는 원래 건반 발음행에서 직접 인접한 두 동시치기다. `changed_shared`, `same_grip`, `disjoint`는 각각 일부 건반을 재사용하면서 그립 변경, 동일 그립, 공통 건반 없음이며 합은 분모와 같다. `transferred`는 바뀐 그립 세 행의 앞뒤 전환 모두 재타가 있지만 세 행 내내 이어지는 건반은 없는 경우이며 분모는 `linked_triples`다. 구간 예시만 250ms 이내의 연속 다섯 동시치기에서 찾았다. 매번 그립은 바뀌고, 인접 행은 건반을 공유하며, 같은 건반이 연속 네 행을 모두 차지하는 창이 없어야 한다. 전곡 통계나 MinaCalc에는 이 예시 선택 조건이 들어가지 않는다. 이 짧은 창은 선별된 165개 중 164개, 다른 160개 중에서도 104개에 있었다. 창의 존재만으로 전곡 TECH 주축을 정할 수 없다.

## 조사한 범위

| StepManiaOnline 팩 | 실계산 4키 차분 | 검색 조건 충족 | 이 중 Chordjack 1위 |
|---|---:|---:|---:|
| 4key Jack House 120-180 BPM Chordjack Collection | 123 | 113 | 104 |
| Compulsive Chordjack Collection | 102 | 41 | 39 |
| Martzi's Chordjack Minipack | 14 | 11 | 9 |
| Shiner Pack #2 - OMG Minijacks | 61 | 0 | 0 |
| Jumpstream Of Fighters Vol. 1 | 25 | 0 | 0 |
| **합계** | **325** | **165** | **152** |

299개 SM의 4키 블록 326개 중 1개는 입력이 0행이었다. 같은 곡에 동봉된 DWI 16개는 중복 수록에서 제외했다. 팩을 가로질러 한 차트키가 두 번 나온다. 두 파일의 2,174행 건반 마스크는 같고 입력 시각은 최대 약 0.016ms 차이였다. 키를 한 번씩 세면 **324개 중 164개**, 그중 **151개**에서 CJ가 1위다. 코드잭 팩을 의도적으로 많이 골랐으므로 이 비율은 조사한 팩에만 해당한다. 제목에 1.1x 같은 문구가 들어간 차분도 그 파일의 재생률 1.0배로 측정했다.

Jack House의 **Glimmer**는 29.13 대 12.26으로 큰 차이를 보였다. 1,235쌍 중 1,079쌍이 그립을 바꾸며 건반을 공유했다. Jack House는 [제작자 배포글](https://community.etternaonline.com/t/release-4key-jack-house-120-180-bpm-chordjack-collection/1194)과 [미러](https://stepmaniaonline.net/pack/5362)로 출처를 확인했다. 해당 팩의 Magic Night 1.1x는 EO에 있는 다른 Magic Night와 차트키가 달라 공식 링크를 배정하지 않았다.

## Etterna 본체 버전과 제3자 수치 대조

같은 325개 타건열을 공식 Etterna 0.74.4의 MinaCalc 515와 0.75.1의 527로 각각 계산했다. 미리 정한 큰 격차 조건을 515에서 151개, 527에서 165개가 통과했고 두 버전에 공통인 것은 148개다. 팩 간 중복 차트키를 빼면 **147개**다. 위 대표 여섯 차분은 두 버전에서 모두 이 조건을 통과했다. Flurry of Sakura의 Chordjack은 515에서 26.35, 527에서 26.99였고 두 버전 모두 JackSpeed는 13.70이었다. [공식 515 재현 방법](reproduce_515.md) · [버전별 차분 실측](native515.tsv)

Prism은 같은 이름의 축을 제공하지만, API의 계산기·버전 표기는 `etterna-515 / prismcalc-2.2@0.4.0`이다. 공식 Etterna 소스로 빌드한 515에서 직접 확인한 값과 다르다. 3439·4808 팩에서 실제 건반과 타건열까지 대조한 105개 중 65개에서 527과 Prism 양쪽 모두 Chordjack이 JackSpeed보다 높았다. 39개는 527에서만 그 순서였고 1개에서는 양쪽 모두 JackSpeed가 높았다. Flurry of Sakura를 예로 들면 Prism은 Chordjack 21.62, JackSpeed 26.90이었다. Prism의 밀리초 타건열을 원본 515에 다시 넣어도 Chordjack 약 26.3, JackSpeed 13.70이었다. 시간 반올림만으로 이 역전을 설명할 수 없었고 정확한 원인은 미확인이다. [Prism 대조표](prism.tsv) · [원본 일치·제외 기준](PRISM.md) · [해당 차분의 Prism 응답](https://prism.am/api/charts/e8998ae53cbd0984b13f7e47277f5f7fe7f8aaa0474e1abb1656ec4f296131a9/ratings?rate=1.0&calc=minacalc)

다른 구현에서도 같은 방향인 사례로 **Scarlet Rose · Challenge**가 있다. Chordjack/JackSpeed가 Etterna 515에서 30.71/23.70, 527에서 30.55/23.70, Prism에서 31.88/26.66이었다. **Sendan Life (katagirl bootleg) · Hard**는 각각 24.64/20.18, 25.25/20.18, 26.48/20.26이었다. 후자는 527과 Prism의 세 가지 선별 조건을 동시에 충족한 105개 중 유일한 차분이다. Etterna 515에서의 격차는 4.46이다. [Scarlet Rose](https://etternaonline.com/songs/146225/258789/1) · [Sendan Life](https://etternaonline.com/songs/146209/258773/1)

## 통제 대조와 7키 해석

125ms와 100ms에서 각각 양손 한 타씩, 총 256행·512타의 합성 4키를 계산했다. 100ms에서 각 레인 128타인 `[13][24]`의 Chordjack/JackSpeed는 5.95/12.32, 같은 128타의 `[13][14][24][23]`은 24.64/12.34였다. 한 건반이 매번 남는 `[13][14]`에서는 25.57/23.86이었다. 같은 시각·타수에서도 재타가 이어지는 손가락과 그립 교체 순서가 두 값을 갈랐다. [합성 8개 수치](controls.tsv) · [게임에 들어 있는 코드잭 설명](https://github.com/etternagame/etterna/blob/2d706147cc4bcf95a8ceb24dc4f4129be207f803/Themes/Rebirth/Languages/en.ini#L280-L285) · [인접 행 처리 소스](https://github.com/etternagame/etterna/blob/2d706147cc4bcf95a8ceb24dc4f4129be207f803/src/Etterna/MinaCalc/Agnostic/MetaRowInfo.h#L85-L129)

OpenLR2에서는 재타하는 손가락을 옮겨 가며 그립을 바꾸는 2·3타 구절을 7키 테크잭의 비교 대상으로 삼는다. 고정 손가락 4타 이상이 따로 이어지거나 화음 자체가 어려우면 JACK·CHORD 기여도 함께 검증해야 한다. 이전 22번의 `55→22→11`처럼 화음이 없어도 짧은 재타 인계가 생긴다. 4키 CJ 값으로 7키 TECH 점수를 환산하지 않았다. 이번 작업은 실제 사례 조사와 계산 검증이며 신규 적합 0회, 게임의 v53S와 EASY/HARD는 그대로다.

[복원·계산·검산 명령](REPRODUCE.md) · [팩 및 파일 지문](sources.json)
