#pragma once
#include "model44.hpp"
namespace chart_radar::v57::motion {
struct Mechanisms {
    double motor=0.,pressure=0.,fit=0.,intensity=0.,repeat=0.,direct=0.,native=0.;
    unsigned winner=0;
    std::array<double,4> contribution{};
};
// Exact observation of contact.hpp::effortAt, including the selected maximum.
// "fit" itself uses common hand pressure and must not be called motor-only.
inline Mechanisms mechanisms(size_t axis,const v53::field::Reading& x) {
    namespace v=v53;Mechanisms r;
    r.motor=v::open_n::motor(axis,x);
    const double base=v::open_n::specific(axis,x,v::open_n::motorMap(r.motor));
    r.pressure=v::open_n::pressure(x);
    const double risk=std::exp(v::transfer::headerSlope*x[v::field::Risk]);
    auto direct=x;if(axis==v::independent::Rehit)direct[v::field::Gesture]=0.;
    r.fit=v::open_n::core(axis,direct,base,r.pressure);
    if(axis==v::independent::Rehit){
        const double evidence=v::together::response(x[v::field::Gesture],11.,8)*v::together::response(r.motor,430.,6);
        r.fit+=evidence*(1.6*std::max(0.,std::sqrt(r.pressure*r.fit)-r.fit)+.043*r.fit);
    }
    namespace ref=v::range_m::anchor;
    const double rate=v::range_m::rate(axis,x);
    r.repeat=ref::points*std::sqrt(.5*rate)*v::together::response(rate,1.,2)*risk;
    const double ratio=std::sqrt(r.motor/ref::motor*r.pressure/ref::pressure);
    r.intensity=std::sqrt(r.motor*ref::points*std::pow(ratio,1.65))*risk;
    r.direct=(axis==v::independent::Rehit?105.:85.)*x[v::field::Gesture+1];
    const std::array<double,3> branches={r.fit,r.intensity,r.repeat};
    r.winner=std::distance(branches.begin(),std::max_element(branches.begin(),branches.end()));
    r.contribution[r.winner]=.95*x[v::field::Unit]*branches[r.winner];
    r.contribution[3]=.05*x[v::field::Unit]*r.direct;
    r.native=v::returns_o::effortAt(axis,x,true);
    const double reconstructed=std::accumulate(r.contribution.begin(),r.contribution.end(),0.);
    if(std::abs(reconstructed-r.native)>1.e-9)throw std::runtime_error("native effort component reconstruction mismatch");
    return r;
}
}
