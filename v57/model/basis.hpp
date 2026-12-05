#pragma once
#include "model44.hpp"

// Actual deployed physical conversion terms, before display rounding. These
// are neither finished radar scores nor a blend with historical predictions.
namespace chart_radar::v57::jack_family {
using Features=std::array<double,8>;
inline constexpr std::array<double,8> prior={
    v53::balance::coeff[3][0],v53::balance::coeff[3][1],
    v53::balance::coeff[4][0],v53::balance::coeff[4][1],
    v53::balance::coeff[1][0],v53::balance::coeff[1][1],
    v53::balance::coeff[1][2],v53::balance::coeff[1][3]};
inline Features basis(const v53::field::Observations& actions,const v53::balance::Load& load) {
    const double jack=actions[3][v53::field::Gesture+2];
    const double chord=actions[4][v53::field::Gesture+2];
    const double tech=v53::returns_o::points(v53::independent::Coordination,actions[1]);
    return {jack,jack*std::log1p(jack/v53::balance::centre),
            chord,chord*std::log1p(chord/v53::balance::centre),
            tech,tech*std::log1p(tech/v53::balance::centre),
            std::sqrt(tech*v53::balance::units[1][0]*std::pow(load.peak[1],1.4)),
            v53::balance::units[1][1]*std::pow(load.work[1],.65)};
}
inline Features basis(const v44::Sections& sections) {return basis(sections.actions,sections.actionLoad);}
inline std::array<double,3> predict(const Features& x,const Features& b=prior) {
    return {x[0]*b[0]+x[1]*b[1],x[2]*b[2]+x[3]*b[3],
            x[4]*b[4]+x[5]*b[5]+x[6]*b[6]+x[7]*b[7]};
}
}
