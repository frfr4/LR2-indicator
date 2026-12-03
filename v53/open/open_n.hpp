#pragma once
#include "range_m.hpp"
#include "unit_n.hpp"

namespace chart_radar::v53::open_n {
using namespace independent;
using field::Reading;
using field::Observations;

using field::Risk;
using field::Unit;
using fingers::Results;
using together::response;
using transfer::combine;
namespace ref=range_m::anchor;
inline double cents(double v) {return std::round(v*100.)/100.;}

// One conversion factor from key clocks alone. It tends to one for
// unseen movement profiles and has no breakpoints on the score axis.
inline double physicalUnit(const articulation::Profile& profile) {
    static_assert(std::size(scale::coefficient)==std::size(scale::reference));
    articulation::Profile standardized{};
    for(size_t i=0;i<profile.size();++i)
        standardized[i]=(std::log1p(profile[i])-scale::center[i])/scale::sigma[i];
    double adjustment=0.,nearest=0.;
    for(size_t i=0;i<std::size(scale::coefficient);++i) {
        double distance=0.;
        for(size_t j=0;j<profile.size();++j) {
            const double gap=standardized[j]-scale::reference[i][j]/20.;
            distance+=gap*gap;
        }
        const double similarity=std::exp(-scale::gamma*distance/profile.size());
        nearest=std::max(nearest,similarity);
        adjustment+=scale::coefficient[i]*similarity;
    }
    // An isolated exercise far from every measured profile should use
    // the absolute unit. Do not extrapolate the sign of tiny residuals.
    const double support=upper::ramp((nearest-.10)/.15);
    return std::exp(adjustment*support);
}

template<class Frames,class All>
Observations observe(const Frames& keys,const Motion& motion,const All& full,double total) {
    articulation::Profile profile{};
    const auto parent=articulation::measure(keys,motion,full,total,profile);
    const double factor=physicalUnit(profile);
    Observations out{};
    for(size_t a=0;a<Skills;++a) {
        std::copy(parent[a].begin(),parent[a].end(),out[a].begin());
        out[a][Unit]=factor;
    }
    const auto phrases=field::phrases(keys);
    out[Flow][field::Gesture]=std::sqrt(phrases.flow);
    out[Stream][field::Gesture]=std::sqrt(phrases.stagger);
    out[Rehit][field::Gesture]=std::sqrt(phrases.stop);
    return out;
}

// The last measured segment continues in the same unit as the two samples
// defining it. No second conversion after finger/gesture classification.
inline double motorMap(double raw) {
    const auto& xs=fingers::sourcePoints;
    const auto& ys=fingers::displayPoints;
    size_t i=1;
    while(i+1<std::size(xs) && xs[i]<raw)++i;
    return ys[i-1]+(raw-xs[i-1])*(ys[i]-ys[i-1])/(xs[i]-xs[i-1]);
}
inline double pressure(const Reading& x) {
    double sum=0.;
    for(size_t j=0;j<24;++j)
        sum+=together::scale[j]*std::pow(std::log1p(x[together::Pressure+j]),2.5);
    return sum;
}
inline double motor(size_t a,const Reading& x) {
    fingers::Reading row{};
    std::copy_n(x.begin(),row.size(),row.begin());
    return fingers::rawEffort(a,row);
}
// The grip, rhythm and wrist detectors are evidence for the same movement.
// Combine competing explanations before pricing the common keyboard effort.
inline double specific(size_t a,const Reading& x,double h) {
    using namespace together;
    double y=h;
    switch(a) {
        case Flow: y+=31.*response(x[Movement],25.,6); break;
        case Stream: y=std::hypot(y,255.*response(x[Movement],20.,6)); break;
        case Rehit: y+=49.*response(x[Movement],16.,7); break;
        case Grip: y=.87*h+.13*(720.*response(x[Movement]+.55*x[31],19.,5)
                      +150.*response(x[Rotation],10.)); break;
        case Deck: y=h*(.64+.25*response(x[Movement],3.5,4))+124.*response(x[5],2.)
                      +435.*response(x[Finger],80.,4); break;
    }
    return y;
}

inline double core(size_t a,const Reading& x,double base,double p) {
    using transfer::A; using transfer::B; using transfer::C; using transfer::D;
    double y=base;
    if(a!=Deck) {
        // Relative reliability of a whole-keyboard observation. A phrase on
        // the same clock increases confidence, never bills the pressure twice.
        const double mid=a==Flow?23.:a==Stream?20.:10.;
        const double evidence=response(x[field::Gesture],mid,10)*response(y,500.,6);
        y*=std::exp(.128*std::tanh(std::log((p+1.)/(y+1.))/.4));
        y+=.25*evidence*std::max(0.,p-y);
    }
    if(a==Flow)
        y+=55.*response(x[A],49.5,14)*response(x[B],42.,6);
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
    double v=y*std::exp(transfer::headerSlope*x[Risk]);
    using namespace articulation;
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
        const double rapid=775.*response(x[articulation::Dose],21.,10)*response(v,450.,10);
        v=combine(v,rapid,16)*(1.+.032*response(x[Shift],9.,6));
        // Calibrated only on single-key projections (bridge_k.py).
        const double effort=std::sqrt(x[ReturnCarry]*x[ReturnEnergy]);
        const double bridge=12.7*effort/std::hypot(1.,effort/42.4);
        v=combine(v,bridge*std::exp(transfer::headerSlope*x[Risk]),12);
    }
    if(a==Deck)v=combine(v,720.*response(x[Shift],6.,8),12);
    return v;
}
inline double unscaled(size_t a,const Reading& x) {
    const double raw=motor(a,x),base=specific(a,x,motorMap(raw));
    const double p=a==Deck?base:pressure(x);
    const double fit=core(a,x,base,p);
    const double ratio=std::sqrt(raw/ref::motor*p/(a==Deck?ref::wrist:ref::pressure));
    const double rate=range_m::rate(a,x);
    const double repeated=ref::points*std::sqrt(.5*rate)*upper::ramp((rate-.55)/.90);
    const double intensity=ref::points*std::pow(ratio,1.65);
    const double risk=std::exp(transfer::headerSlope*x[Risk]);
    return std::max(fit,std::max(repeated,intensity)*risk);
}
inline double points(size_t a,const Reading& x) {
    return cents(unscaled(a,x)*x[Unit]);
}
inline Results score(const Observations& x) {
    Results out{};
    for(size_t a=0;a<Skills;++a)out[a]=points(a,x[a]);
    return out;
}
inline double endurance(double debt) {
    // pattern50 integrates 8 s and 24 s loads, with faster repayment on rests.
    const double work=debt/400.;
    return cents(.80*debt*response(work,.93,4));
}
inline double reading(double dose,double decisions) {
    return cents(70.*std::sqrt(dose*decisions));
}
}
