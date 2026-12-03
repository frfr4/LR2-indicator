#pragma once
#include "upper.hpp"
#include "anchors_m.hpp"

namespace chart_radar::v53::range_m {
using namespace independent;
using field::Observations;
using field::Reading;
using field::observe;
using field::Unit;
using field::Risk;
using fingers::Results;

// Use the action model before any of the H, I, J or L.2 tail curves.
// Keyboard pressure is derived from the bare-key clock. For the platter
// take the mapped-key / wrist overlap measurement before J's compression.
inline double intensity(size_t a,const Reading& x) {
    fingers::Reading row{};
    std::copy_n(x.begin(),row.size(),row.begin());
    const double motor=fingers::rawEffort(a,row)/anchor::motor;
    double effort=0.;
    if(a==Deck) {
        together::Reading deck{};
        std::copy_n(x.begin(),deck.size(),deck.begin());
        effort=together::points(Deck,deck)/anchor::wrist;
    } else {
        for(size_t j=0;j<24;++j)
            effort+=together::scale[j]*std::pow(std::log1p(x[together::Pressure+j]),2.5);
        effort/=anchor::pressure;
    }
    return std::sqrt(motor*effort);
}

// Columns 0..2 are the fast, sustained and reserve peaks of *this*
// action: fresh chord fingers, uneven re-entry, disjoint single strokes,
// isolated returns, repeated grips or scratch heads. No other output is read.
// At twice the supported rate the rate estimate equals the upper anchor.
// It keeps increasing even if the fitted timing detectors have saturated.
inline double rate(size_t a,const Reading& x) {
    double r=0.;
    for(size_t j=0;j<3;++j)r+=x[j]/anchor::rate[a][j];
    return r/3.;
}

inline double points(size_t a,const Reading& x) {
    const double fit=upper::display(field::points(a,x));
    const double ratio=intensity(a,x);
    const double r=rate(a,x);
    const double load=anchor::points*std::max(0.,1.+1.5*(ratio-1.05));
    const double repetition=anchor::points*std::sqrt(.5*r)*upper::ramp((r-.55)/.90);
    // Independent estimates of the same action. Do not add the action twice.
    // Preserve TOTAL's continuous risk factor on both new estimates.
    const double high=std::max(load,repetition)*std::exp(transfer::headerSlope*x[Risk]);
    return std::max(fit,std::round(100.*high)/100.);
}

inline Results score(const Observations& x) {
    Results out{};
    for(size_t a=0;a<Skills;++a)out[a]=points(a,x[a]);
    return out;
}
}
