// 원본 손동작·게이지와 동결 S에서 연구용 외부 두 예측 및 난도 보정을 계산한다.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <vector>

template<class T> T readOne() {
    T value;
    if (!std::cin.read(reinterpret_cast<char*>(&value), sizeof(value))) throw std::runtime_error("input");
    return value;
}
std::vector<double> readVector(std::size_t n) {
    std::vector<double> v(n);
    if (!std::cin.read(reinterpret_cast<char*>(v.data()), n*sizeof(double))) throw std::runtime_error("vector");
    return v;
}

int main() try {
    const auto d=readOne<std::uint32_t>(), h=readOne<std::uint32_t>();
    const auto rows=readOne<std::uint32_t>(), gauge=readOne<std::uint32_t>();
    if (d!=228 || h!=48 || gauge>1 || rows>2000) throw std::runtime_error("dimensions");
    const auto dim=d+h;
    const auto xm=readVector(d), xs=readVector(d), bank=readVector(d*h), bias=readVector(h);
    const auto hm=readVector(h), hs=readVector(h), beta=readVector(2*dim), center=readVector(2*dim);
    const auto ym=readVector(2), ys=readVector(2);
    const auto sm=readOne<double>(), ss=readOne<double>();
    const auto remove=readVector(4), mean=readVector(2), sd=readVector(2);
    const auto simple=readVector(2), full=readVector(4);
    for (unsigned i=0;i<rows;i++) {
        const auto base=readOne<double>();
        auto x=readVector(d);
        if (gauge==0) x.back()=1./x.back();
        for (unsigned k=0;k<d;k++) x[k]=(x[k]-xm[k])/xs[k];
        x.resize(dim);
        for (unsigned u=0;u<h;u++) {
            double v=bias[u];
            for (unsigned k=0;k<d;k++) v+=x[k]*bank[k*h+u];
            x[d+u]=(std::max(v,0.)-hm[u])/hs[u];
        }
        std::array<double,4> out{};
        for (unsigned t=0;t<2;t++) {
            double value=0;
            for (unsigned k=0;k<dim;k++) value+=(x[k]-center[t*dim+k])*beta[t*dim+k];
            out[t]=ym[t]+ys[t]*value;
        }
        const auto z=(base-sm)/ss;
        out[2]=base+simple[0]+simple[1]*z;
        out[3]=base+full[0]+full[1]*z;
        for (unsigned t=0;t<2;t++) {
            const auto residual=out[t]-(remove[t]+z*remove[2+t]);
            out[3]+=full[2+t]*(residual-mean[t])/sd[t];
        }
        for (double p:out) if (!std::isfinite(p)) throw std::runtime_error("nonfinite");
        std::cout.write(reinterpret_cast<char*>(out.data()), sizeof(out));
        std::array<double,4> cents{};
        std::transform(out.begin(),out.end(),cents.begin(),[](double value) { return std::round(100.*value); });
        std::cout.write(reinterpret_cast<char*>(cents.data()), sizeof(cents));
    }
    if (std::cin.peek()!=std::char_traits<char>::eof() || !std::cout) throw std::runtime_error("trailing data");
    return 0;
} catch (const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
