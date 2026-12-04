# 외부 7키 복잡도 교사를 사용한 TECH 실험

Java로 Be-Music Library의 원배치 SP 경향을 구하고 OpenLR2의 양 장비 손동작을 사용해 상대 COMPLEX를 설명하는 계수를 학습했다. COMPLEX는 기술의 존재 범위가 넓어서 테크잭 주축의 직접 정답으로 해석할 수 없다. 개인 판정·선수 기록을 교사에 넣지 않았다.

2955개 학습·선발 원본에서 노트 수 불일치 9개·조건 분기 7개를 제외해 2939개 교사값을 얻었다. 외부 포화·비양수 조건 제외 후 학습 2338차분 1397원곡, 선발 531차분 317원곡이다. [사전 계획](protocol.md)의 설정 곱셈을 본문에 1920으로 잘못 적었다. 열거한 인자와 실제 실행은 4×4×3×2×2×5 = **960설정**, 설정마다 원곡 교차검증 3회와 전체 학습 1회를 실행했다. 3840회에서 960개 설정의 교차검증 예측 지문이 모두 달랐다. 파일 지문에 들어간 사전 계획 원문은 그대로 두고 이곳에 산술을 정정한다.

원곡균형 상대 로그잔차 절대오차는 교차검증 0.06686→0.04091, 선발 0.07183→0.04110이었다. 그러나 명시된 타축이 상위 둘 안에 남는 선발 근거는 258/282에서 257/282가 됐다. 이를 보존한 설정이 0개여서 885번 계수는 진단용으로 동결했다. 외부 교사 모방에 성공해도 사람의 TECH 주축 분리가 개선됐다는 증거는 별도로 필요하다. 6420개와 새 원본 768개를 C++로 재계산해 Python TECH와 최대 9.7×10⁻¹² 아래, 다른 일곱 축 50,316개가 전부 같았다.

## 재현

아래 PRIVATE는 기존 인계에 따라 복원한 비공개 루트다. Python 3.12와 NumPy, JDK 21을 썼다. 외부 압축 원본은 GitHub의 e89673cd1751283a09f853f7f708344f4239fd4a(원본 SHA-256 b24745d4451d21ce6308db56caaeb5ea976d0bcef9e01a189ea0bb184791239c), Maven Central org.json:json:20230618 JAR은 7004007a9fd87fe1d86f673b472c0372e5bc50bacb724c029a6112d7c4b4a640이다. 원본과 JAR은 비공개 묶음의 delta 폴더에도 있다.

```bash
D="$PRIVATE/radarlearn-20261204/delta"
SRC=v53/tabletransfer/radarlearn/delta
mkdir -p "$D/classes"
find "$D"/bms-library-*/src -name '*.java' > "$D/java.list"
java -XX:ActiveProcessorCount=1 -m jdk.compiler/com.sun.tools.javac.Main -encoding UTF-8 -d "$D/classes" -classpath "$D/json.jar" @"$D/java.list" "$SRC/Teach.java"
python "$SRC/teacher.py" "$PRIVATE"
OPENBLAS_NUM_THREADS=1 python "$SRC/train.py" "$PRIVATE"
OPENBLAS_NUM_THREADS=1 python "$SRC/train.py" "$PRIVATE" --predict "$PRIVATE/radarlearn-20261204/data/external/native.tsv" --output "$D/external-predictions.tsv"
python "$SRC/verify.py" "$PRIVATE"
```

각 특징 조합의 다섯 벌점 결과·계수와 입력 및 소스 버전을 완료할 때마다 저장한다. 중단 후 같은 명령은 완료한 조합을 읽는다. 공개 결과는 집계와 고정 계수를 포함한다. [개발 집계](result.json) · [동결 모델](model.json) · [C++ 검산](audit.json)
