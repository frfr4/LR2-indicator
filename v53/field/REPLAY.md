# v53L~L.2 재현

[결과와 한계](README.md) · [복구 출발점](../articulation/README.md) · [최신 인수인계](upper/인수인계.TXT)

## 원본 차분이 없는 환경

저장소 루트에서 실행한다. 첫 검사는 Python 표준 라이브러리만 사용한다. 6,238개 순서, 요약행, 고정 메타데이터, 모든 신규 시계의 마스크와 오차, 최종 확인군과 세 판의 주축을 검사한다.

```sh
F=v53/field
sha256sum -c "$F"/SHA256SUMS.txt
python "$F"/archive_check.py
```

[K.1 재현 절차](../articulation/README.md)의 native-D, native-K와 K.npz를 준비한다. K.npz는 K의 recheck_k.py가 만든 파일이다. C++17, Python 3.12, NumPy, SciPy, scikit-learn을 썼다. 아래는 보존한 시계를 읽는 단계다. report_l.py에 속도표를 주지 않으면 저장된 속도표의 원속을 현재 관측과 대조한다. 실제 원본을 새로 반전·변속하지는 않는다.

```sh
set -e
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
P=v53/articulation
F=v53/field
U="$F"/ruler
T="$F"/upper
compile_f() { c++ -std=c++17 -O2 -Inative-D/LR2/chart_radar -I"$P" -Iv53/transfer -Iv53/concurrent -Iv53/recovery_hand -Iv53/gesture -Iv53/independent "$@"; }
compile_f "$F"/replay.cpp -o replay-L
python "$F"/cohort_l.py
python "$F"/clock_l.py
python "$F"/verify_l.py L.npz ./replay-L
python "$F"/report_l.py L.npz
python "$U"/ruler_l.py
python "$U"/validate_unit.py K.npz L.npz
python "$U"/report_unit.py
python "$T"/select_upper.py K.npz L.npz
python "$T"/report_upper.py
sha256sum -c "$F"/SHA256SUMS.txt
```

## 연속 설치와 합성 검사

원본 트리를 덮어쓰지 않고 각 단계마다 새 이름으로 복사한다. 세 설치기가 직전 버전과 일치하는지 검사한다. SQLite 헤더 및 라이브러리가 필요하다.

```sh
cp -R native-K native-L
python "$F"/install.py native-L
cp -R native-L native-L1
python "$U"/install.py native-L1
cp -R native-L1 native-L2
python "$T"/install.py native-L2
build() { c++ -std=c++17 -O2 -I"$R" "$@" -lsqlite3; }
for v in L L1 L2
do
    case "$v" in
        L) B="$F" ;;
        L1) B="$U" ;;
        L2) B="$T" ;;
    esac
    R="native-$v/LR2/chart_radar"
    for n in separation_check grip_check v47_runtime_check
    do
        build "$R/tests/$n.cpp" -o "$n-$v"
        "./$n-$v" "cache-$n-$v"
    done
    build "$B"/isolation.cpp -o "isolation-$v"
    "./isolation-$v"
    build "$B"/catalog_check.cpp -o "catalog-$v"
    mkdir -p "tables-$v"
    tag=$(printf '%s' "$v" | tr 'A-Z' 'a-z')
    gzip -dc "$B/results/charts-v53$tag.tsv.gz" > "tables-$v/charts-v53$tag.tsv"
    "./catalog-$v" "tables-$v"
    build "$B"/sensitivity.cpp -o "speed-$v"
    build -DDIRECT_ONLY v53/independent/ablate.cpp -o "direct-$v"
    build v53/independent/ablate.cpp -o "pairs-$v"
    build v52/replay_one.cpp -o "game-$v"
done
build "$F"/gestures.cpp -o gestures-L
./gestures-L
build v53/transfer/clock_check.cpp -o timing-L
./timing-L
python "$F"/check_l.py ./direct-L
python "$U"/check_unit.py ./direct-L1
python "$T"/check_upper.py ./direct-L2
```

## MD5가 일치하는 원본이 2,627개 있을 때

아래의 verified-bms에는 시각이 있는 각 차분을 소문자 MD5.bms로 넣는다. 관련 4개는 판정 대상과 별도로 계수한다. 배포판 데이터베이스와 분리한 임시 폴더에서 세 상태를 실행한다. 원본의 경로만으로 가짜 자료를 합성하지 않는다.

```sh
compile_f "$P"/extract.cpp -o extract
python "$F"/clock_l.py ./extract verified-bms all
./replay-L verified-bms/*.bms > original.tsv
python "$F"/verify_l.py L.npz ./replay-L original.tsv
for v in L L1 L2
do
    "./speed-$v" verified-bms/*.bms > "speed-$v.tsv"
    "./pairs-$v" verified-bms/*.bms > "pairs-$v.tsv"
done
python "$F"/report_l.py L.npz speed-L.tsv
python "$U"/report_unit.py speed-L1.tsv
python "$T"/report_upper.py speed-L2.tsv
python "$F"/check_l.py ./direct-L --pairs pairs-L.tsv --game ./game-L verified-bms
python "$U"/check_unit.py ./direct-L1 --pairs pairs-L1.tsv --game ./game-L1 verified-bms
python "$T"/check_upper.py ./direct-L2 --pairs pairs-L2.tsv --game ./game-L2 verified-bms
R=native-L/LR2/chart_radar
build "$F"/trace.cpp -o trace-L
./trace-L verified-bms/498516ee078bc29c373a3a81c2103185.bms > "$F"/results/trace.tsv
python "$F"/archive_check.py
sha256sum -c "$F"/SHA256SUMS.txt
```

[데이터 선택](cohort_l.py)과 [추가 시계](clock_l.py)는 게임의 채점 경로와 분리돼 있다. L은 241개 기존 관측값에 각 축의 동작 증거 한 개를 추가했다. 원본이 없을 때도 보존 시계에서 계산한 K.1, L, L.1과 L.2를 검산할 수 있다. 과거 상태의 실제 재시작·좌우 반전·스크래치 제거는 검산 기록과 구분한다.
