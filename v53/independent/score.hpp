#pragma once
#include "effort.hpp"
#include "response.hpp"

namespace chart_radar::v53::independent {
using Results = std::array<double, Skills>;
inline double points(size_t a, const std::array<double,40>& observations) {
    double value=0.;
    constexpr size_t n=40;
    for(size_t i=0;i<n;++i) {
        const double x=observations[i]/unit[a][i];
        const double linear=x<=1.?x:1.+std::log(x);
        const auto* w=weight[a]+i;
        value+=w[0]*std::sqrt(x)+w[n]*linear+w[2*n]*(2*x*x/(1.+x*x))+w[3*n]*(3*x/(2.+x));
    }
    return std::round(100.*gain*std::pow(value,exponent))/100.;
}
inline Results score(const Inputs& measured) {
    Results out{};
    for(size_t a=0;a<Skills;++a)out[a]=points(a,measured[a]);
    return out;
}
}
