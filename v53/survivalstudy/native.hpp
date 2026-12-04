#pragma once
#include "survival.hpp"
#include <fstream>
#include <numeric>

namespace survival_study {
using Panel = std::array<Summary,12>;
// Frozen #1161. The generated file contains regression coefficients only.
struct Model {
    std::array<double,15> mx{},sx{};
    std::array<double,3> mz{},sz{};
    std::array<double,6> beta{};
    std::array<double,25> gamma{};
    explicit Model(const char* file) {
        std::ifstream in(file);
        auto load=[&](auto& a) { for (auto& v:a) if (!(in>>v)) throw std::runtime_error("동결 계수 부족"); };
        load(mx);load(sx);load(mz);load(sz);load(beta);load(gamma);
        double extra;
        if (in>>extra) throw std::runtime_error("동결 계수 초과");
    }
    double delta(const Panel& panel) const {
        std::array<double,15> x{};
        std::array<double,3> z{};
        for (int k=0;k<3;++k)x[k]=std::log1p(panel[0][k]);
        for (int k=0;k<3;++k) for (int device=0;device<2;++device) {
            double values[6],mean=0.,sq=0.;
            for(int n=0;n<6;++n){values[n]=std::log1p(panel[n*2+device][3+k]);mean+=values[n]/6.;}
            for(double v:values)sq+=(v-mean)*(v-mean)/6.;
            x[3+k]+=.5*mean;
            x[6+k]+=.5*std::sqrt(sq);
        }
        for (const auto& p:panel) {
            for(int level=0;level<3;++level) for(int k=0;k<2;++k)
                x[9+2*level+k]+=std::log1p(p[6+8*level+k])/12.;
            constexpr int level=6+8*2;
            z[0]+=std::asinh(p[level+2]-p[level+1])/12.;
            z[1]+=std::asinh(p[level+6]-p[level+2])/12.;
            z[2]+=std::asinh(100.*(p[level+7]-p[level+4]))/12.;
        }
        for(std::size_t j=0;j<x.size();++j)x[j]=(x[j]-mx[j])/sx[j];
        for(std::size_t j=0;j<z.size();++j)z[j]=(z[j]-mz[j])/sz[j];
        std::array<double,25> base{};
        base[0]=1.;
        std::copy(x.begin(),x.end(),base.begin()+1);
        for(int i=0;i<3;++i)base[16+i]=x[3+i]*x[3+i];
        for(int i=0;i<6;++i)base[19+i]=x[4]*x[9+i];
        double result=-std::inner_product(gamma.begin(),gamma.end(),base.begin(),0.);
        for(int i=0;i<3;++i)result+=z[i]*beta[i]+x[1]*z[i]*beta[i+3];
        return result;
    }
};
} // namespace survival_study
