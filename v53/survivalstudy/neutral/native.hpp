#pragma once
#include "../native.hpp"

namespace neutral_survival {
// Frozen #1515. No runtime TOTAL or actual POOR argument is accepted.
struct Model {
    std::array<double,13> mx{},sx{};
    std::array<double,6> mz{},sz{};
    std::array<double,18> beta{};
    std::array<double,23> gamma{};
    explicit Model(const char* file) {
        std::ifstream in(file);
        auto load=[&](auto& a){for(auto& v:a)if(!(in>>v))throw std::runtime_error("중립 계수 부족");};
        load(mx);load(sx);load(mz);load(sz);load(beta);load(gamma);
        double extra;
        if(in>>extra)throw std::runtime_error("중립 계수 초과");
    }
    double delta(const survival_study::Panel& panel) const {
        std::array<double,13> x{};std::array<double,6> z{};
        x[0]=std::log1p(panel[0][0]);
        for(int device=0;device<2;++device) {
            for(int k=0;k<3;++k) {
                double a[6],mean=0.,s=0.;
                for(int j=0;j<6;++j) {a[j]=std::log1p(panel[j*2+device][3+k]);mean+=a[j]/6.;}
                for(double v:a)s+=(v-mean)*(v-mean)/6.;
                x[1+k]+=.5*mean;x[4+k]+=.5*std::sqrt(s);
            }
            for(int k=0;k<2;++k) {
                double a[6],mean=0.,s=0.;
                for(int j=0;j<6;++j) {
                    auto& p=panel[j*2+device];
                    constexpr int level=6+8;
                    a[j]=std::asinh(k?p[level+3]:p[level+2]-p[level+1]);
                    mean+=a[j]/6.;
                }
                for(double v:a)s+=(v-mean)*(v-mean)/6.;
                z[k]+=.5*mean;z[2+k]+=.5*std::sqrt(s);
                z[4+k]+=(device?-1.:1.)*mean;
            }
        }
        for(const auto& p:panel) {
            if(p[1]!=10.)throw std::runtime_error("중립 POOR 불일치");
            for(int level=0;level<3;++level) for(int k=0;k<2;++k)
                x[7+2*level+k]+=std::log1p(p[6+8*level+k])/12.;
        }
        for(int j=0;j<13;++j)x[j]=(x[j]-mx[j])/sx[j];
        for(int j=0;j<6;++j)z[j]=(z[j]-mz[j])/sz[j];
        std::array<double,23> c{};
        c[0]=1.;
        std::copy(x.begin(),x.end(),c.begin()+1);
        for(int j=0;j<3;++j)c[14+j]=x[1+j]*x[1+j];
        for(int j=0;j<6;++j)c[17+j]=x[2]*x[7+j];
        double result=-std::inner_product(c.begin(),c.end(),gamma.begin(),0.);
        for(int j=0;j<6;++j)result+=z[j]*(beta[j]+x[2]*beta[6+j]+(x[3]-x[1])*beta[12+j]);
        return result;
    }
};
} // namespace neutral_survival
