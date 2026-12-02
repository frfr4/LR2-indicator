#pragma once
#include "pattern53.hpp"
#include "pattern_weights.hpp"

namespace chart_radar::v53::risk {
using study::Axes;
using study::Evidence;
inline Axes classify(const Axes& base,const Evidence& e) {
    const double key=std::max(1.,e.keys);
    std::array<double,16> rate{e.fresh,e.mini,e.changes,e.coupled,13.5*std::sinh(e.split/720.),
        std::pow(e.distributed/12.5,1./1.27),15.*std::sinh(e.repeated/720.),
        e.scratch,e.scratchRepeat,e.platterTogether,e.scratchHold,e.residual*key,
        e.retaps,e.busy,e.held,e.mapped};
    std::array<double,16> x{};
    for(size_t j=0;j<rate.size();++j) {rate[j]/=key;x[j]=std::log1p(rate[j]);}
    std::array<double,4> ev{};
    constexpr std::array<int,4> own{0,1,4,7};
    for(size_t i=0;i<ev.size();++i) {
        double logit=parameters[i][0];
        for(size_t j=0;j<x.size();++j)logit+=parameters[i][j+1]*x[j];
        ev[i]=std::max(0.,std::tanh(.5*logit))*std::min(1.,x[own[i]]/.06);
    }
    const double window=std::clamp(e.keySpan/4.,0.,1.);
    const double peak=*std::max_element(base.begin(),base.end());
    const double supportRange=std::clamp((supportEnd-peak)/(supportEnd-supportStart),0.,1.);
    const double w=weight*window*window*(3.-2.*window)*supportRange;
    Axes out=base;
    constexpr std::array<int,4> axis{study::Notes,study::Jack,study::Delay,study::Scratch};
    for(size_t i=0;i<ev.size();++i)out[axis[i]]*=1.+w*ev[i];
    const double split=rate[4]/(.45+rate[4]);
    out[study::Delay]*=1.+w*delayGain*split;
    const double grip=rate[2]*rate[3],direct=grip/(grip+.36);
    const double shared=std::clamp((rate[2]-rate[1])/std::max(1.e-9,rate[1]),0.,1.)*
        std::min(1.,rate[3]/std::max(1.e-9,rate[12]));
    const double chord=direct+(1.-direct)*ev[1]*shared;
    out[study::Chord]*=1.+w*chord;
    const std::array<double,8> support{ev[0],x[11],split,ev[1],chord,0.,ev[3],0.};
    double before=0.,after=0.;
    for(int j:study::primary){before=std::max(before,base[j]);after=std::max(after,out[j]);}
    if(after<=0.)return base;
    for(int j:study::primary){
        double v=out[j]*before/after;
        v+=(.5+.4*std::clamp(support[j],0.,1.))*std::max(0.,base[j]-v);
        out[j]=v;
    }
    const Axes learned=out;
    const std::array<double,8> active{rate[0],rate[11],rate[4],rate[1]+rate[12],std::sqrt(grip),0.,rate[7]+rate[8]+rate[10],0.};
    for(int j:study::primary) {
        const double here=learned[j];
        if(here<=0.)continue;
        const double target=std::min(base[j],.97*before);
        const double lift=(1.-std::exp(-5.*active[j]))*std::max(0.,target-here);
        const double distance=std::max(1.e-9,before-here);
        for(int k:study::primary)if(learned[k]>=here)
            out[k]=std::max(out[k],learned[k]+lift*(before-learned[k])/distance);
    }
    for(int j:study::primary)out[j]=std::round(100.*out[j])/100.;
    return out;
}
}
