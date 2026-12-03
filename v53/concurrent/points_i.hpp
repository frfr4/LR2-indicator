#pragma once
#include "together.hpp"
#include "rating.hpp"
#include "scale_i.hpp"

namespace chart_radar::v53::together {
using fingers::Results;
inline double response(double x,double half,int exponent=2) {
    double u=std::pow(x/half,exponent);
    return u/(1.+u);
}

inline double points(size_t a,const Reading& x) {
    fingers::Reading original{};
    std::copy_n(x.begin(),original.size(),original.begin());
    const double h=fingers::points(a,original);
    double y=h;
    switch(a) {
        case Flow: y+=31.*response(x[Movement],25.,6); break;
        case Stream: y+=90.*response(x[Movement],20.,6); break;
        case Rehit: y+=49.*response(x[Movement],16.,7); break;
        case Grip:
            y=.87*h+.13*(720.*response(x[Movement]+.55*x[31],19.,5)
                         +150.*response(x[Rotation],10.));
            break;
        case Deck:
            y=h*(.64+.25*response(x[Movement],3.5,4))+124.*response(x[5],2.)
              +435.*response(x[Finger],80.,4);
            break;
    }
    // The pressure scale only sees physical inputs in this channel.
    // The log derivative in y is at least 1-.32, even at the crossover.
    if(a!=Deck) {
        double ref=0.;
        for(size_t j=0;j<24;++j)ref+=scale[j]*std::pow(std::log1p(x[Pressure+j]),2.5);
        // Only the pressure reference tapers outside the calibrated range.
        // This continuation has unit slope at tailStart. Scores stay unbounded.
        if(ref>tailStart)ref=tailStart-tailWidth*std::expm1(-(ref-tailStart)/tailWidth);
        y*=std::exp(.32*.4*std::tanh(std::log((ref+1.)/(y+1.))/.4));
    }
    return std::round(y*100.)/100.;
}

inline Results score(const Observations& x) {
    Results result{};
    for(size_t a=0;a<Skills;++a)result[a]=points(a,x[a]);
    return result;
}
}
