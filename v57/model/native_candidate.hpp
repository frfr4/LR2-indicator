#pragma once
#include "basis.hpp"

// Research wrapper around the exact product entry point. The const Sections
// object and its gauge observations are never modified. The five other axes
// are copied directly from v54 and the saved common coefficients affect only
// the three declared display axes.
namespace chart_radar::v57::jack_family {
inline Scores candidateScores(const v44::Sections& measured,const Features& coefficients) {
    auto result=v44::scores(measured);
    const auto value=predict(basis(measured),coefficients);
    constexpr std::array<size_t,3> target={3,4,1};
    for(size_t a=0;a<target.size();++a)
        result[detailOrder[target[a]]]=std::round(100.*value[a])/100.;
    return result;
}
}
