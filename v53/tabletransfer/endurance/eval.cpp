// 동결 OOF 기본값과 원시 누적 손 일량에서 연구용 점수 세 가지를 추론한다.
#include <array>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <vector>

template<typename T> T get() {
    T x;
    if (!std::cin.read(reinterpret_cast<char*>(&x),sizeof(x))) throw std::runtime_error("input");
    return x;
}

std::vector<double> numbers(unsigned n) {
    std::vector<double> x(n);
    if (!std::cin.read(reinterpret_cast<char*>(x.data()),n*sizeof(double))) throw std::runtime_error("vector");
    return x;
}

int main() try {
    const auto n=get<uint32_t>(), width=get<uint32_t>();
    if (!n || n>1568 || width!=48) throw std::runtime_error("shape");
    const auto bias=get<double>();
    std::array<std::vector<double>,2> weights,means,sd;
    for (unsigned k=0;k<2;++k) {
        weights[k]=numbers(width+1); means[k]=numbers(width); sd[k]=numbers(width);
    }
    for (unsigned i=0;i<n;++i) {
        const auto base=get<double>();
        std::array<double,3> out{base+bias,base,base}, cents{};
        for (unsigned k=0;k<2;++k) {
            double delta=weights[k][0];
            for(unsigned j=0;j<width;++j) {
                const auto raw=get<double>();
                if (raw<0 || !std::isfinite(raw) || sd[k][j]<=0) throw std::runtime_error("feature");
                delta+=weights[k][j+1]*(std::log1p(raw)-means[k][j])/sd[k][j];
            }
            out[k+1]+=delta;
        }
        for (unsigned k=0;k<out.size();++k) {
            if (!std::isfinite(out[k])) throw std::runtime_error("score");
            cents[k]=std::round(out[k]*100.);
        }
        std::cout.write(reinterpret_cast<char*>(out.data()),sizeof(out));
        std::cout.write(reinterpret_cast<char*>(cents.data()),sizeof(cents));
    }
    if (std::cin.peek()!=std::char_traits<char>::eof() || !std::cout) throw std::runtime_error("trailing");
    return 0;
} catch(const std::exception &e) { std::cerr<<e.what()<<'\n'; return 1; }
