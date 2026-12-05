# 레이더·EASY/HARD 합당성 감사

**현재 결과는 전체 합당성 기준 미달이다.** 난도 구간별 레이더 증가와 일부 게이지·배치 방향은 설명되지만, 현재 원본의 적합 제외 공개 참조60개에서 EASY/HARD 모두 허용오차 안에 든 것은5개다. 과거 S의 더 큰 적합 제외 비교군에서도23/255개뿐이다. 두 표본을 독립 합산하거나 같은 구성의 개선 비교로 해석하지 않는다.

[전체 결과](RESULTS.md) · [도표](radar-clear-audit.png) · [사전 규약](protocol.md) · [인수인계](인수인계.TXT)

## 세 가지 근거

- [카탈로그 전수](catalog/README.md): S6,238행의 축별 분포, HARD기준 눈금, 실제 시각/잠정 상태, 정확 차분 사례. S배포표와JACK수정전 nativeS를 별도로 대조한다.
- [공개 난도·플레이어 근거](evidence/README.md): 과거S 적합 제외 EASY258/HARD255의 오차와 과거BEST 검증의 사용 이력. [현재 원본60개 대조](evidence/fresh-native.md)는 별도다.
- [활성 소스·원본 동작](native/README.md): 고유1,007원본과522배치/배속 조건의 저장 관측,57조건 추가진단, 게이지·표시·잠정값 교체 경로.

새 적합0회, 새 독립 인간 평가0회, 제품 수정0건, Windows/game 빌드·패키징·게시0회. 개인 기록·판정·원본BMS·차분별 보조목표는 Git에 포함하지 않았다.

도표는 공개 집계만으로 재현한다.

```bash
python -B v53/coherence/plot.py
```

각 분과의 재현 명령과 입력 지문은 해당 README와 JSON에 있다. Windows플레이판은S이며 직전JACK구절 간섭 수정의 소스 적용기는 `v53/jackcalibration/install.py`다. 이번 감사는 이 채택 상태를 변경하지 않았다.
