#pragma once
#include "fingers.hpp"
#include "model_h.hpp"

namespace chart_radar::v53::fingers {
using Results=std::array<double,Skills>;
using Reading=std::array<double,CountFeatures>;

inline double motor(size_t a,const Reading& x) {
    const auto cost=[&](size_t i,double scale) {return std::log1p(x[i]/scale);};
    switch(a) {
        case Flow: return .06*cost(88,15.);
        case Coordination: return .115*cost(160,16.)+.065*cost(161,40.)+.08*cost(162,8.)+.22*cost(163,4.);
        case Stream: return .23*cost(3,10.)+.055*cost(108,7.);
        case Rehit: return .13*cost(88,4.)+.055*cost(93,6.)+.055*cost(163,13.)
                           +.12*std::log1p(std::pow(x[6]/60.,4.));
        case Grip: return .055*cost(93,12.)+.58*std::log1p((x[183]/78.)*(x[183]/78.))
                          +.12*std::log1p(std::pow(x[31]/25.,4.));
        case Deck: return .022*x[2]+.031*x[5]+.11*cost(17,.6)+.065*cost(83,8.)+
                          .065*cost(93,2.)+.052*cost(108,12.);
    }
    return 0.;
}

// One call has access to the measurements of a single skill only.
inline double points(size_t a,const Reading& x) {
    double value=.62*motor(a,x);
    for(size_t j=0;j<160;++j) {
        const double u=x[j]/unit[a][j];
        value+=weight[a][j]*2.*u/(1.+u)+weight[a][j+CountFeatures]*2.*u*u/(1.+u*u);
    }
    const double raw=500.*value;
    constexpr size_t end=std::size(sourcePoints)-1;
    double mapped=0.;
    if(raw>sourcePoints[end])
        mapped=displayPoints[end]+190.*std::log1p((raw-sourcePoints[end])/260.);
    else for(size_t j=1;j<=end;++j)if(raw<=sourcePoints[j]) {
        const double fraction=(raw-sourcePoints[j-1])/(sourcePoints[j]-sourcePoints[j-1]);
        mapped=displayPoints[j-1]+fraction*(displayPoints[j]-displayPoints[j-1]);
        break;
    }
    return std::round(100.*mapped)/100.;
}

inline Results score(const Observations& observations) {
    Results out{};
    for(size_t a=0;a<Skills;++a)out[a]=points(a,observations[a]);
    return out;
}
}
