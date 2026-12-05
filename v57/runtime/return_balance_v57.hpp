#pragma once
#include "sections.hpp"
#include "axis_r.hpp"
#include "return_balance_weights_v57.hpp"

namespace chart_radar::v57::runtime {
using Terms=std::array<double,8>;
// Physical inputs are exactly the source-corrected native conversion terms:
// JACK linear/log, CHORD linear/log, TECH linear/log/peak/work.
inline Terms terms(const v44::Sections& measured) {
    const auto& load=measured.actionLoad;
    const double jack=measured.actions[3][v53::field::Gesture+2];
    const double chord=measured.actions[4][v53::field::Gesture+2];
    const double tech=v53::returns_o::points(v53::independent::Coordination,measured.actions[1]);
    return {jack,jack*std::log1p(jack/v53::balance::centre),
            chord,chord*std::log1p(chord/v53::balance::centre),
            tech,tech*std::log1p(tech/v53::balance::centre),
            std::sqrt(tech*v53::balance::units[1][0]*std::pow(load.peak[1],1.4)),
            v53::balance::units[1][1]*std::pow(load.work[1],.65)};
}
// Returned order is JACK, CHORD, TECH. No identity or finished old score enters.
inline std::array<double,3> raw(const Terms& x) {
    const auto& b=coefficients;
    return {x[0]*b[0]+x[1]*b[1],x[2]*b[2]+x[3]*b[3],
            x[4]*b[4]+x[5]*b[5]+x[6]*b[6]+x[7]*b[7]};
}
inline std::array<double,3> raw(const v44::Sections& measured) {return raw(terms(measured));}
inline Scores apply(Scores result,const v44::Sections& measured) {
    const auto values=raw(measured);
    constexpr std::array<size_t,3> target={3,4,1};
    for(size_t j=0;j<target.size();++j)
        result[detailOrder[target[j]]]=std::round(100.*values[j])/100.;
    return result;
}
}
