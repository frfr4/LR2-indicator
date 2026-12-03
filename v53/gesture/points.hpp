#pragma once
#include "gesture.hpp"
#include "curves.hpp"

namespace chart_radar::v53::gesture {
using Results = std::array<double, Skills>;
inline double points(size_t a, const std::array<double,CountFeatures>& observations) {
    double value=0.;
    constexpr size_t n=CountFeatures;
    for(size_t i=0;i<n;++i) {
        const double x=observations[i]/unit[a][i];
        const double linear=x<=1.?x:1.+std::log(x);
        const auto* w=weight[a]+i;
        value+=w[0]*std::sqrt(x)+w[n]*linear+w[2*n]*(2*x*x/(1.+x*x))+w[3*n]*(2*x/(1.+x));
    }
    const double raw=500.*value;
    if(raw<sourcePoints[1])
        return std::round(100.*displayPoints[1]*std::pow(raw/sourcePoints[1],1.18))/100.;
    const size_t end=std::size(sourcePoints)-1;
    double result=displayPoints[end]+250.*std::log1p(std::max(0.,raw-sourcePoints[end])/400.);
    for(size_t j=1;j<=end;++j) if(raw<=sourcePoints[j]) {
        const double ratio=(raw-sourcePoints[j-1])/(sourcePoints[j]-sourcePoints[j-1]);
        result=displayPoints[j-1]+ratio*(displayPoints[j]-displayPoints[j-1]);
        break;
    }
    return std::round(100.*result)/100.;
}
inline Results score(const Observations& measured) {
    Results out{};
    for(size_t a=0;a<Skills;++a)out[a]=points(a,measured[a]);
    return out;
}
}
