#pragma once
#include "exchange.hpp"
#include "points_i.hpp"
#include "risk_j.hpp"

namespace chart_radar::v53::transfer {
using fingers::Results;
using together::response;

// Combine independent evidence about the same movement without counting
// its entire effort twice. No other channel's output enters this function.
inline double combine(double a,double b,int power) {
    return std::pow(std::pow(a,power)+std::pow(b,power),1./power);
}

inline double points(size_t a,const Reading& x) {
    together::Reading parent{};
    std::copy_n(x.begin(),parent.size(),parent.begin());
    double y=together::points(a,parent);
    if(a==Flow)
        y*=1.+.16*response(x[A],49.5,14)*response(x[B],42.,6);
    if(a==Rehit)
        y=combine(y,426.*response(std::sqrt(x[A]*x[B]),7.5,6)*response(y,125.,6),14);
    if(a==Grip) {
        // Accumulated counts alone used to saturate on slow repetitions.
        // Both types of regrip require effort in this same hand action.
        const double anchor=725.*response(x[A],32.,4)*response(x[B],8.,6)*response(y,370.,8);
        const double pair=765.*response(x[C],35.,12)*response(y,550.,14);
        y=combine(combine(y,anchor,14),pair,22);
    }
    if(a==Deck) {
        const double wrist=std::sqrt(x[A])*std::pow(x[B],.4)*std::pow(x[C]/5.,.1);
        y=combine(y,650.*response(wrist,6.5,4),12);
        y=combine(y,440.*response(x[D],3.35,7),10);
        y*=1.-.105*(1.-response(y,350.,5));
    } else {
        const double movement=std::sqrt(x[together::Pressure+15]*x[together::Pressure+23]);
        const double strain=std::sqrt(x[together::Pressure+10]*x[together::Pressure+18]);
        const double effort=std::pow(movement/100.,.6)*std::pow(strain/25.6,.4);
        const double gain=.18*(response(effort,1.,6)-.57);
        y*=1.+gain*(1.-response(y,535.,10));
    }
    // Smooth, strictly increasing continuation past the supported tail.
    if(y>750.)y=750.+145.*std::log1p((y-750.)/145.);
    return std::round(y*std::exp(headerSlope*x[Risk])*100.)/100.;
}

inline Results score(const Observations& x) {
    Results out{};
    for(size_t a=0;a<Skills;++a)out[a]=points(a,x[a]);
    return out;
}
}
