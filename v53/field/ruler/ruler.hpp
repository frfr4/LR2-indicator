#pragma once
#include "field.hpp"
#include "offset.hpp"

namespace chart_radar::v53::ruler {
using namespace independent;
using field::Reading;
using field::Observations;
using field::observe;
using field::Unit;
using field::Risk;
using fingers::Results;
inline double display(double y) {
    constexpr auto low=articulation::scale::lower;
    constexpr auto high=articulation::scale::upper;
    if(y<=low)return y;
    const double u=std::min(1.,(y-low)/(high-low));
    const double t=std::min(y/100.,double(std::size(offset)-1));
    const size_t i=std::min(size_t(t),std::size(offset)-2);
    const double shift=offset[i]+(t-i)*(offset[i+1]-offset[i]);
    return std::round((y+u*u*(3.-2.*u)*shift)*100.)/100.;
}
inline Results score(const Observations& x) {
    auto out=field::score(x);
    for(double& y:out)y=display(y);
    return out;
}
}
