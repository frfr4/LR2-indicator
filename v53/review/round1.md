# 레이더 1차 판정 대조

사용자가 익숙한 차분을 골라 보낸 101개를 [최초 선정표](README.md)의 ID와 MD5로 연결했다. [판정 원문](round1.txt) · [101개 주축·보조·메모와 C/D 점수](round1.tsv) · [실측 동작](round1-motion.tsv)

## 내 예상과 실제 레이더

주축을 특정할 수 있는 97개에서 1위가 공동주축 중 하나이면 적중으로 셌다. C는 Windows 배포판, D는 360개를 선정할 때 쓴 연구판이다. ‘그 외’에는 후반에만 등장하는 동작 등 메모에만 나온 축도 들어간다. 선정과 응답 모두 편향이 있어 이 비율을 6,238개 전체로 일반화하기 어렵다.

| 비교 대상 | 주축 적중 | 보조축을 1위로 선택 | 그 외 |
|---|---:|---:|---:|
| 검토용으로 제시한 축 | 76/97 (78.4%) | 6 | 15 |
| 배포 C | 72/97 (74.2%) | 9 | 16 |
| 연구 D | 74/97 (76.3%) | 7 | 16 |

C와 D가 모두 맞은 차분은 68개다. C에서 D로 바뀌면서 6개를 더 맞혔고 4개를 놓쳤다. 공식 HARD가 있고 관측 플레이어가 1,000명 이상인 73개에선 D가 61개를 맞혔다. 26점대에선 C가 8/13, D가 6/13이다. 특히 26-12와 26-15는 C의 DELAY가 주축에 들어갔고 D가 NOTES로 바꾸면서 빠졌다.

| 사용자 주축 | 주축에 포함된 차분 수 | D 1위가 이 축인 수 | D에서 이 축이 최고점의 80% 이상 | 제시한 후보 중 주축 적중 |
|---|---:|---:|---:|---:|
| NOTES | 44 | 31 | 35 | 26/28 |
| DELAY | 18 | 15 | 17 | 13/16 |
| JACK | 18 | 6 | 14 | 12/18 |
| CHORD | 18 | 14 | 15 | 15/20 |
| SCRATCH | 12 | 8 | 12 | 10/15 |
| TECH | 1 | 0 | 0 | 선정 대상 외 |

가운데 두 열은 사용자 주축별로 계산했다. 한 차분에 여러 주축이 들어갈 수 있으므로 열의 합이 97을 넘을 수 있다. 마지막 열은 최초 예상 축별로 묶은 결과다. JACK 단독 주축 10개 중 D가 1위로 맞힌 것은 6개다.

## 점수 계산에서 막히는 곳

[D의 분류 함수](../etterna/etterna_attribution.hpp)는 C의 NOTES와 DELAY 중 큰 값을 두 축에 다시 배분한다. 반면 CHORD는 C의 CHORD를 하한으로 둔다. 공통 배율로 조정해도 이 순서는 같다. 그래서 15-10에서는 두 흐름 축에 배분할 수 있는 최대치가 115.98이고 CHORD는 최소 565.17이다. 17-06도 각각 221.33과 581.02다. 이 두 채보에서 NOTES·DELAY 분류기만 조정하면 NOTES를 CHORD의 80%까지 올릴 수 없다.

13-10에서도 D는 NOTES를 308.20에서 327.70으로 올려 이 한도까지 배분했지만 JACK은 448.15였다. 26-04에서는 NOTES가 이미 한도인 406.70이고 JACK은 710.40이다. 구간마다 다른 동작을 합칠 때 주축과 국소 난점에 얼마씩 점수를 줄지 검증할 필요가 있다.

## 원본 입력에서 확인한 차이

시각은 채보 첫 입력부터의 경과 시간이다. 건반 행은 같은 시각의 모든 건반을 묶은 것이며, 스크래치만 있는 행은 건반 행 사이의 연속성을 끊지 않는다. 실제 운지는 기록에 없으므로 해당 건반이 거듭 등장한 횟수를 센다.

- **JACK과 CHORD** — 코드잭 정석 11-11·19-08·21-04·21-06·21-12에서 D의 1위가 모두 CHORD였다. 다만 앞 네 개는 JACK도 최고점의 80% 이상이다. 같은 건반이 연속으로 등장한 최장 길이는 각각 13·13·7·5·6행이다. 반면 D가 CHORD로 분류한 JACK 주축 25-14·26-05·26-06은 각각 3번 65행(6.857초), 7번 66행(6.429초), 3번 118행(11.471초)이다. 25-14의 118초 부근에서는 346과 23이 번갈아 나오면서 3번 하나가 계속 남는다. 26-05는 SCRATCH도 공동주축으로, 스크래치 274회 중 225회가 건반과 동시다. 화음 사이 공통 건반 비율과 특정 건반이 계속 남는 정도를 구별해야 한다.
- **TECH가 섞인 JACK** — 17-14 Apollo에서 62.032~63.000초에 3번이 여덟 행 연속 나온다. 간격은 약 97·194·97·194·97·194·97ms다. 짧게 두 번 치고 한 칸 비우는 동작을 반복한다. 23-10 hypocrite는 같은 건반의 최장 연속 출현이 3행이다. 긴 연타 위주로 보면 두 사례 모두 설명하기 어렵다. TECH를 언급한 15개에서 D의 TECH가 최고점의 80%에 이른 경우는 0개다. TECH의 역할을 주축으로 명시한 05-04는 JACK 197.92, SCRATCH 194.51, TECH 21.33이다. TECH 관련 언급은 주축, 보조, 동작 설명이 섞여 있다.
- **NOTES와 분할 DELAY** — 21-08 FIONA [Hi]는 1,553건반 행 중 473행이 동시치기다. 16.7·33.3·50.0·66.7ms 간격의 전환은 각각 81·181·638·258회이고, 이 1,158회는 모두 앞뒤 건반이 겹치지 않았다. 예를 들어 5.8초의 37 동시치기 뒤에 1·4·6·5·2가 잘게 나뉘어 들어오고 6.0초에 37로 돌아온다. 계단의 방향뿐 아니라 여러 건반을 시간차로 풀어 치는 흐름도 DELAY의 근거다.
- **국소 JACK과 곡 전체의 NOTES** — 13-10에서 889건반 행 중 625행이 동시치기다. 바로 앞 행과 건반이 겹친 전환은 57/888회이고 78.163~78.980초에는 7번이 8행 연속 나온다. D는 JACK 448.15, NOTES 327.70으로 주·보조가 바뀌었다. 26-03에도 후반의 짧은 재타가 있지만 5.581~36.837초에는 448행 연속으로 직전 행과 겹치는 건반이 없다.
- **폭타 속 분할 입력** — 26-04의 마지막 136.800~175.200초에 이어진 526행 중 520행이 동시치기다. 525번 전환에서 직전 행과 건반을 공유한 경우는 0회다. 간격은 75ms 494회, 50ms 23회, 25ms 8회다. 138.750초의 147, 138.800초의 25, 138.850초의 36, 138.900초의 12457이 한 예다. D는 JACK 710.40, NOTES 406.70, DELAY 86.57이다. 중반 66.0~67.2초에는 4번이 9행 연속 등장한다. 전곡의 단일 최대치로 판단하면 이런 구간 차이가 사라진다.
- **SCRATCH** — 정석 11-15 Here we go！ (TM edit)는 스크래치 380회 중 217회가 건반과 동시이고 C·D 모두 SCRATCH가 1위다. 제가 SCRATCH로 제시한 15개 중 4개는 사용자가 NOTES 주축·SCRATCH 보조로 분류했다. 스크래치의 빈도와 곡 전체에서 그 동작이 차지하는 비중을 함께 봐야 한다.

## 공동주축과 보조축

기존 진단 방식에 따라 NOTES·DELAY·JACK·CHORD·SCRATCH·TECH 최고점의 80% 이상을 강축으로 표시했다. 이 값은 정답 판정선이나 보조축의 목표 높이를 뜻하지 않는다.

| 공동주축 13개 | C | D |
|---|---:|---:|
| 모든 공동주축이 강축에 포함 | 6 | 9 |
| 강축 집합이 공동주축과 정확히 일치 | 4 | 6 |

| ID | 사용자 공동주축 | D 강축 | 관찰 |
|---|---|---|---|
| 09-07 | JACK+SCRATCH | NOTES+SCRATCH | NOTES가 보조에서 1위로 올라가고 JACK이 빠졌다 |
| 13-01 | NOTES+DELAY+CHORD | DELAY | 90회의 공통 건반이 있는 화음 전환 중 85회가 76초까지 등장한다. 76.000~109.167초에는 435행 동안 직전 행과 겹치는 건반이 없다 |
| 15-10 | NOTES+CHORD | CHORD | NOTES 115.98, CHORD 565.17 |
| 17-06 | NOTES+CHORD | CHORD | NOTES 221.33, CHORD 581.02 |

나머지 9개 중 11-05에는 사용자가 보조로 지정한 SCRATCH도 강축에 포함된다. 26-05에는 CHORD가 더 들어가고, 26-15에는 NOTES·CHORD가 더 들어간다. 26-15는 두 주축을 모두 강하게 표시하면서도 1위는 NOTES다. 보조 DELAY 6개는 D에서 최고점의 12.2~76.0%로 분포하며 26-04에서 가장 낮다.

## 판정 처리와 재현

05-04의 ‘tech 주축’과 05-12의 ‘tech 보조’를 해당 역할에 반영했다. 21-08은 ‘delay의 정석’을 DELAY 주축으로 읽었다. 13-06의 SCRATCH와 25-07의 JACK은 보조만 명시되어 있다. 17-11의 JACK+TECH+DELAY와 23-10의 TECH JACK 정석은 원문에 있는 동작 설명을 보존하고 주축 순위를 열어 두었다. 이 네 차분도 원본 시각 및 점수 대조에는 들어간다.

저장소 루트에서 아래 두 명령으로 대조표를 재생성할 수 있다. 입력 시각은 [이전 9개를 포함한 보존 자료](../compound/results/key-events.tsv.gz)와 [추가 92개의 파생 시각](round1-events.tsv.gz)에 있다. 추가 92개는 [채보 뷰어](https://bms-score-viewer.pages.dev/)에서 7키와 원본 MD5를 확인하고 [기존 추출기](../compound/windows.cpp)로 측정했다. 총 113,459행이다. 입력 시각을 다시 뽑으려면 두 번째 명령에 `--originals 원본폴더 --decoder 추출기경로`를 붙인다.

```sh
python v53/review/check_round1.py
python v53/review/round1_motion.py
```

## 제 예상 또는 D 1위가 주축과 달랐던 25개

| ID | 차분 | 사용자 주축 | 보조 | 제 예상 | C 1위 | D 1위 |
|---|---|---|---|---|---|---|
| 03-01 | [work.it \[hump day\]](https://bms-score-viewer.pages.dev/view?md5=d1f9e7ff31d79e9b4506ae5ae06595d8) | NOTES | SCRATCH | SCRATCH | NOTES | NOTES |
| 03-02 | [ブラーブルー \[蒼ひ空\]](https://bms-score-viewer.pages.dev/view?md5=e7fd7f0663aed3b7aa8c3422ee389d69) | NOTES | — | DELAY | DELAY | DELAY |
| 03-06 | [はるいろ こみち \[春\]](https://bms-score-viewer.pages.dev/view?md5=34aa8b9d669442d347dfd42833b67d6a) | CHORD | NOTES | CHORD | NOTES | NOTES |
| 03-10 | [ラケシスと永遠の祈祷者 \[Coeli\]](https://bms-score-viewer.pages.dev/view?md5=d4be913786b347383b6f2691dd9a3259) | CHORD | — | JACK | NOTES | NOTES |
| 03-12 | [Air -★Beginner-](https://bms-score-viewer.pages.dev/view?md5=4c5c0544707fa4160526be09af8c7f0a) | NOTES | — | DELAY | NOTES | DELAY |
| 03-15 | [Assault TAXI](https://bms-score-viewer.pages.dev/view?md5=70b6f38f9a5536c0826c15155c471d51) | NOTES | SCRATCH | SCRATCH | DELAY | NOTES |
| 05-04 | [ハルトマンの妖怪少女～VirusⅤ \[ANOTHER\]](https://bms-score-viewer.pages.dev/view?md5=ff9f25ad005083c6173b565d054405c0) | TECH | SCRATCH | JACK | JACK | JACK |
| 05-12 | [Calamity Fortune \[F\]](https://bms-score-viewer.pages.dev/view?md5=1b72e8f6439a698e78f94be16470b789) | NOTES | TECH | DELAY | DELAY | DELAY |
| 05-13 | [duty](https://bms-score-viewer.pages.dev/view?md5=d063d3666b36cc14b176cd4438487dee) | JACK | NOTES | JACK | DELAY | NOTES |
| 07-08 | [theme of Maia -maniac-](https://bms-score-viewer.pages.dev/view?md5=bbddc2d9fec5b477bb1d61f30b43dff5) | JACK | — | SCRATCH | JACK | SCRATCH |
| 09-07 | [Plasma Strike (small-boss7)](https://bms-score-viewer.pages.dev/view?md5=9231d374ad83470ac856401fac855888) | JACK+SCRATCH | NOTES | SCRATCH | NOTES | NOTES |
| 13-10 | [ブクレシュティの人形師 -Hな人-](https://bms-score-viewer.pages.dev/view?md5=c2ac802983ea02860d72b154b95bb89f) | NOTES | JACK | JACK | JACK | JACK |
| 17-09 | [ERIS \[yumether\]](https://bms-score-viewer.pages.dev/view?md5=cfbf1406aed383c0bfbe09b325c5cb46) | CHORD | SCRATCH | JACK | DELAY | NOTES |
| 19-05 | [ε-δ (FOOLISH)](https://bms-score-viewer.pages.dev/view?md5=b8c0c37082328a75e9fe4913933765e2) | NOTES | CHORD+SCRATCH | CHORD | CHORD | CHORD |
| 19-13 | [NO NIGHT MORE SOUL! \[HARDEST\]](https://bms-score-viewer.pages.dev/view?md5=9672a8604e4072221ed4f100eb5010f6) | NOTES | SCRATCH | SCRATCH | SCRATCH | SCRATCH |
| 25-08 | [volcanic　-大噴火-](https://bms-score-viewer.pages.dev/view?md5=f4e281917921e455059a2c17c9d3cfc7) | NOTES | JACK+CHORD+SCRATCH | SCRATCH | SCRATCH | SCRATCH |
| 25-12 | [NEW ANACHRONISM -もう、主人公になれない-\[魔界公式\]](https://bms-score-viewer.pages.dev/view?md5=4e71e16bd460e51093dee96df9488a19) | SCRATCH | — | CHORD | CHORD | CHORD |
| 25-14 | [sensitive -IR-](https://bms-score-viewer.pages.dev/view?md5=fad6820e676a64dc7fe16dca0dac95dd) | JACK | — | CHORD | CHORD | CHORD |
| 26-02 | [ShootingStar](https://bms-score-viewer.pages.dev/view?md5=9c4bd1df00984d7b3593b5d669cffc26) | NOTES | CHORD | NOTES | JACK | JACK |
| 26-03 | [CODE-F -soar to the Frontier-](https://bms-score-viewer.pages.dev/view?md5=d7cae692a376eaeaa6355c8d2fa3d73b) | NOTES | — | JACK | JACK | JACK |
| 26-04 | [人形楽団　～ Puppet Ensemble ・∀・ ～](https://bms-score-viewer.pages.dev/view?md5=8415338dd1be9b89e9d2059920dee9eb) | NOTES | DELAY | JACK | JACK | JACK |
| 26-05 | [blue traces \[\*&gt;ω&lt;\*\]](https://bms-score-viewer.pages.dev/view?md5=5a087786a7f91a114d36a2dedc90c99d) | JACK+SCRATCH | — | CHORD | CHORD | CHORD |
| 26-06 | [G e n g a o z o \_ F U C](https://bms-score-viewer.pages.dev/view?md5=517791cedc3793c7475014dfbbf47a05) | JACK | — | CHORD | CHORD | CHORD |
| 26-12 | [Legend of Seeker \[FULL\]](https://bms-score-viewer.pages.dev/view?md5=cfad3baadce9e02c45021963453d7c94) | DELAY | — | NOTES | DELAY | NOTES |
| 26-15 | [Lucifuge Rofocale \[ω＝＝э\]](https://bms-score-viewer.pages.dev/view?md5=ede8adc3386ba97ecaed8431192b3dd2) | DELAY+JACK | SCRATCH | NOTES | DELAY | NOTES |
