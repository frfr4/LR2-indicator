# 순수 배속 검산에서 JACK·CHORD만 읽는 경로

기본 전수 검사는 기존 게임 헤더와 [속도 검산기](speed.cpp)를 사용한다. 여기서는 같은 표본을 고른 뒤 조기 그룹화 단계에서 최종 두 축에 전달되는 값만 계산하는 검산 전용 대안을 비교했다. 셋 중 어떤 배속을 고르더라도 키 마스크, 마이크로초, TOTAL 및 S의 적분 규칙은 같다. [계산 경로](speed_sample.hpp)

- 구식 그룹화가 합친 타건이 있으면 기존 S는 두 축의 하위 특징을 원시 시계로 다시 계산한다. 공통 단위 `physicalUnit`에는 구식 그룹화의 24개 압력이 들어가므로 그 부분은 구식 그룹화에서 유지했다.
- 수비·유지·교체 등 손동작의 64단계 과거 비교도 공통 단위에 쓰인다. 시간축에 배율을 적용한 뒤 다시 추출한다. 현재 축에 전달되지 않는 턴테이블 전용 계산은 빈 턴테이블 입력으로 처리한다.
- GCC 14.2 단일 프로세스에서 같은 20차분을 같은 순서로 한 번씩 실행한 사용자 CPU 시간은 기본 21.14초, 동일 기본 소스에 `-O3 -mpopcnt -fno-math-errno -ffp-contract=off`를 적용했을 때 17.47초, 여기에 검산용 경로를 더하면 16.16초였다. 각각 720개 원시값이 원래 결과와 같았다.

별도 100차분은 네 표 합집합을 전수 검사와 같은 해시로 정렬한 뒤 검산 순서의 첫 292개에서 독립 해시순으로 뽑았다. 여섯 배치 × 세 속도 × 두 축의 3,600개 값을 소수 17자리 출력에서 이진 double로 복원해 비트 단위로 대조했다. 차이 0개였고, 매듭 실제 호출 6,978회·재사용 13,188회도 일치했다. 앞선 20차분과 겹치지 않아 두 비교를 합쳐 120차분 4,320개 값을 확인했다. 배치별 전수 결과와 검산용 표본 결과는 별도 집계한다. [독립 재검산](speed_sample_check.py)

```sh
# H는 S 적용 트리의 LR2/chart_radar, SRC는 이 파일이 있는 디렉터리다.
# W와 T는 각각 비공개 작업 폴더와 복원한 tabletransfer 자료 경로다.
mkdir -p "$W"
c++ -std=c++17 -O2 -I"$H" "$SRC/speed.cpp" -o "$W/reference"
sed '/#include "model44.hpp"/a #include "speed_sample.hpp"' "$SRC/speed.cpp" |
    sed 's/const auto value=clock.sample(u,total);/const auto value=speed_audit::sample(clock,u,total);/' > "$W/specialized.cpp"
c++ -std=c++17 -O3 -mpopcnt -fno-math-errno -ffp-contract=off -I"$H" -I"$SRC" \
    "$W/specialized.cpp" -o "$W/specialized"
python -BS "$SRC/speed_sample_check.py" "$T" "$W/reference" "$W/specialized"
```

같은 GCC 옵션에서 GNU ld의 `--wrap`으로 표준 `log/exp/log1p`의 정확한 64비트 입력과 반환값을 저장하는 방식도 시험했다. 입력 비트열이 모두 일치할 때만 libm을 다시 호출하지 않는다. 경험적 함수 근사, 격자 보간 또는 점수 허용 오차를 사용하지 않는다. 동일 20차분의 CPU 시간은 14.62초, 추가 100차분에서는 기본 94.73초, 헤더·컴파일 최적화 85.01초, 캐시까지 적용한 경로 69.36초였다. 기본 대비 가속은 20차분 1.45배·100차분 1.37배였다. 전수 검산을 위한 기본 체크포인트를 도중에 교체할 정도의 1.5배 가속은 얻지 못했다. 두 구현 모두 100차분 3,600개 원시값과 매듭 횟수가 일치했다. [검산용 정확 캐시](speed_math_cache.cpp)

```sh
c++ -std=c++17 -O3 -mpopcnt -fno-math-errno -ffp-contract=off -I"$H" -I"$SRC" \
    "$W/specialized.cpp" "$SRC/speed_math_cache.cpp" -Wl,--wrap=log,--wrap=exp,--wrap=log1p -o "$W/memo"
python -BS "$SRC/speed_sample_check.py" "$T" "$W/reference" "$W/memo"
```

검산기를 직접 실행하거나 같은 순서로 저장한 TSV 두 개를 비교할 수 있다. 전수 검산의 각 작업 프로세스는 단일 스레드이며, 이 캐시도 같은 실행 조건을 전제로 한다. 이 검산은 x86-64 POPCNT 지원 장비에서 실행했다. 게임 소스·배포 캐시·Windows 빌드는 변경하지 않았다.
