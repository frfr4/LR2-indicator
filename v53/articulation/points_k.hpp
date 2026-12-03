#pragma once
#include "articulation.hpp"
#include "points_j.hpp"
#include "model_k.hpp"

namespace chart_radar::v53::articulation {
using transfer::combine;
using together::response;
using fingers::Results;

// Estimate the unit from bare-key motor history once, before reading any
// scores. Do not condition on level, winner, TOTAL, scratch or neighbouring
// axis scores. Profiles far from all observed examples tend to unit 1.
inline double physicalUnit(const Profile& profile) {
    static_assert(std::size(scale::coefficient)==std::size(scale::reference));
    Profile standardized{};
    for(size_t i=0;i<profile.size();++i)
        standardized[i]=(std::log1p(profile[i])-scale::center[i])/scale::sigma[i];
    double adjustment=0.;
    for(size_t i=0;i<std::size(scale::coefficient);++i) {
        double distance=0.;
        for(size_t j=0;j<profile.size();++j) {
            const double gap=standardized[j]-scale::reference[i][j]/20.;
            distance+=gap*gap;
        }
        adjustment+=scale::coefficient[i]*std::exp(-scale::gamma*distance/profile.size());
    }
    return std::exp(scale::limit*std::tanh(adjustment/scale::limit));
}

template<class Frames,class All>
Observations observe(const Frames& keys,const Motion& motion,const All& full,double total) {
    Profile profile{};
    auto x=measure(keys,motion,full,total,profile);
    const double factor=physicalUnit(profile);
    for(auto& row:x)row[Unit]=factor;
    return x;
}

// Extrapolate from the parent above the supported range. The slope of
// log(output) against log(input) stays positive throughout the transition.
inline double convert(double value,double unit) {
    static_assert(1.5*scale::limit*scale::upper < scale::upper-scale::lower);
    const double u=std::clamp((value-scale::lower)/(scale::upper-scale::lower),0.,1.);
    const double factor=std::clamp(unit,std::exp(-scale::limit),std::exp(scale::limit));
    return value*std::pow(factor,(1.-u)*(1.-u)*(1.+2.*u));
}

inline double points(size_t a,const Reading& x) {
    transfer::Reading previous{};
    std::copy_n(x.begin(),previous.size(),previous.begin());
    double v=transfer::points(a,previous);
    if(a==Flow)
        v=combine(v,605.*response(x[Energy],12.,8)*response(v,350.,8),12);
    if(a==Coordination)
        v=combine(v,335.*response(x[Attack],8.,4),12);
    if(a==Stream) {
        const double changing=std::hypot(x[Carry],.38*x[Energy]);
        v*=1.-.18*response(v,130.,6)*(1.-response(changing,15.,9));
    }
    if(a==Rehit) {
        const double solo=std::hypot(x[Energy],1.65*x[Carry]);
        const double burst=346.*response(x[Attack],12.,7)*response(x[Energy],4.7,8)*response(v,100.,8);
        v=combine(v,burst,14)*(.8+.2*response(solo,4.65,9));
        const double rapid=775.*response(x[Dose],21.,10)*response(v,450.,10);
        v=combine(v,rapid,16)*(1.+.032*response(x[Shift],9.,6));
        // Calibrated only on single-key projections (bridge_k.py).
        const double effort=std::sqrt(x[ReturnCarry]*x[ReturnEnergy]);
        const double bridge=12.7*effort/std::hypot(1.,effort/42.4);
        v=combine(v,bridge*std::exp(transfer::headerSlope*x[Risk]),12);
    }
    if(a==Deck)v=combine(v,720.*response(x[Shift],6.,8),12);
    return std::round(convert(v,x[Unit])*100.)/100.;
}

inline Results score(const Observations& x) {
    Results out{};
    for(size_t i=0;i<Skills;++i)out[i]=points(i,x[i]);
    return out;
}
}
