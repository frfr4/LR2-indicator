// Linux GNU ld --wrap용. 단일 스레드 속도 검산 프로세스 안에서만 사용한다.
// 반올림 모드는 실행 중 고정이고 게임 계산은 libm의 errno/부동소수점 예외 플래그를 읽지 않는다.
#include <cstdint>
#include <cstring>

extern "C" double __real_log(double), __real_exp(double), __real_log1p(double);

template<double (*function)(double)>
double exactValue(double input) {
    struct Entry {
        std::uint64_t key;
        double value;
        bool filled;
    };
    static Entry table[4096];
    std::uint64_t key;
    std::memcpy(&key,&input,sizeof(key));
    const auto mixed=(key^(key>>31))*UINT64_C(11400714819323198485);
    auto& entry=table[mixed>>52];
    if(entry.filled && entry.key==key) return entry.value;
    entry.filled=true;
    entry.key=key;
    entry.value=function(input);
    return entry.value;
}

extern "C" double __wrap_log(double x) {return exactValue<__real_log>(x);}
extern "C" double __wrap_exp(double x) {return exactValue<__real_exp>(x);}
extern "C" double __wrap_log1p(double x) {return exactValue<__real_log1p>(x);}
