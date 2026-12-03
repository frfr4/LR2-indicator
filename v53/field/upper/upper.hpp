#pragma once
#include "ruler.hpp"

namespace chart_radar::v53::upper {
using namespace independent;
using field::Reading;
using field::Observations;
using field::observe;
using field::Unit;
using field::Risk;
using fingers::Results;

inline double ramp(double u) {
    u=std::clamp(u,0.,1.);
    return u*u*(3.-2.*u);
}

// Keep K's entry into the upper range. Fade the inferred residual out
// over one calibration interval instead of extending its sparse last bin.
// Continue logarithmically with a positive derivative and no hard ceiling.
inline double display(double y) {
    constexpr double low=articulation::scale::lower,high=articulation::scale::upper;
    if(y<=low)return y;
    double value=y<=750.?y:750.+75.*std::log1p((y-750.)/75.);
    if(y<800.) {
        const double t=y/100.;
        const size_t i=size_t(t);
        const auto& c=ruler::offset;
        value+=ramp((y-low)/(high-low))*ramp((800.-y)/100.)*(c[i]+(t-i)*(c[i+1]-c[i]));
    }
    return std::round(100.*value)/100.;
}

inline Results score(const Observations& x) {
    auto out=field::score(x);
    for(double& y:out)y=display(y);
    return out;
}
}
