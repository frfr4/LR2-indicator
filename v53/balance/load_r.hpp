#pragma once
#include "span.hpp"
#include <bitset>
namespace chart_radar::v53::balance {
inline int width(unsigned x) {return int(std::bitset<8>(x).count());}
struct Load {
    std::array<double,8> peak{},work{};
    std::array<double,36> trace{};
};
inline double square(double x){return x*x;}
// Five physical observables per hand plus the shared reading load are
// integrated on successive onsets. Time passing without an attack repays work.
template<class Keys,class Full> Load measure(const Keys& keys,const Full& full,double normal) {
    Load out{};
    std::array<cadence::Series,7> a{};
    unsigned prev=0,before=0;
    double t0=0.,gap0=0.,reserve=0.,fatigue=0.;
    for(const auto& r:keys) {
        const unsigned k=unsigned(r.keys)&127u;
        if(!k)continue;
        const double t=r.t,dt=t-t0;
        const int w=width(k),old=width(prev),shared=width(k&prev);
        const int fresh=w-shared;
        const double occupied=std::max(width(k&7),width(k&112))+.5*width(k&8);
        const double transfer=std::sqrt(double(width(k^prev))*.5);
        const double keep=std::exp(-dt/.32);
        const double variation=gap0>0.&&dt>0.?std::abs(dt-gap0)/(dt+gap0):0.;
        a[0].add(t,fresh*(1.+.10*occupied));
        if(prev) {
            a[1].add(t,keep*variation*(std::sqrt(w*old)+.35*transfer*(k!=before)+.20*std::abs(w-old)));
            if(!shared)a[2].add(t,keep*std::sqrt(double(w*old))*.06/(dt+.03)*(1.+variation));
            // Onset identity, width and overlap never depend on playing speed.
            // The same phrase can only take less time on pure acceleration.
            if(shared==1)a[3].add(t,1.+.18*transfer);
            if(shared && w>1 && old>1)a[4].add(t,std::sqrt(double(shared*w))+.32*transfer);
        }
        reserve=reserve*std::exp(-dt/1.25)+(.65*w+.35);
        fatigue=fatigue*std::exp(-dt/16.)+reserve*(.65*w+.35);
        a[5].add(t,(.65*w+.35)*std::sqrt(fatigue));
        gap0=dt;t0=t;before=prev;prev=k;
    }
    std::array<double,8> lane{};
    std::array<double,2> side{};
    double prior=0.,rate=0.,slow=0.,lastWheel=-1.;
    struct Hit {double count;std::array<double,6> effort;};
    std::vector<Hit> path;
    double heads=0.;
    for(const auto& r:full) {
        const unsigned k=(unsigned(r.keys)&127u)|(r.scratch?128u:0u);
        if(!k)continue;
        const double t=r.t,g=t-prior;prior=t;
        const double decay=std::exp(-g/.30);
        const double n=width(k);
        double busy=0.,mean=0.;
        for(double& h:side)h*=decay;
        for(int j=0;j<8;++j) {
            lane[j]*=decay;
            if(!(k&(1u<<j)))continue;
            busy=std::max(busy,lane[j]);mean+=lane[j];lane[j]+=1.;
        }
        // Symmetric hand split for the centre key. Deck/key pressure is
        // observable under either turntable placement.
        const double l=width(k&7u)+.5*width(k&8u),h=width(k&112u)+.5*width(k&8u);
        side[0]+=l;side[1]+=h;
        const double hand=std::max(side[0],side[1])/.30;
        if(r.scratch) {
            const double wheel=lastWheel<0.?0.:std::exp(-(t-lastWheel)/.30);
            a[6].add(t,(1.+wheel)*(1.+.16*(n-1.)+.045*(side[0]+side[1])));
            lastWheel=t;
        }
        const double load=n+.45*int(r.scratch);
        rate=decay*rate+load;
        slow=slow*std::exp(-g/4.)+load;
        const double flow=(rate-.5*load)/.30,span=(slow-.5*load)/4.;
        const double repeat=(busy+mean/n)/.6;
        const double demand=.5*flow+.45*span+.55*hand+repeat;
        path.push_back({n,{flow,span,hand,repeat,n,demand}});
        heads+=n;
    }
    for(size_t j=0;j<a.size();++j){out.peak[j]=a[j].maximum().rate;out.work[j]=a[j].work();}
    if(!heads || !(normal>0.))return out;
    // Mean, root fourth moment and last-recoverable burden, all weighted
    // by input count. EASY weights each remaining point against the 20-point
    // margin from a full gauge down to the clear line.
    const double gain=1.2*normal/heads;
    double after=0.;
    std::array<double,6> sum{},four{},worst{},end{},end4{},high{};
    for(auto it=path.rbegin();it!=path.rend();++it) {
        const double n=it->count;
        const double w=std::exp(-after/20.)*(-std::expm1(-gain*n/20.));
        after+=gain*n;
        for(size_t j=0;j<6;++j) {
            const double x=it->effort[j],x4=square(square(x));
            sum[j]+=n*x;four[j]+=n*x4;
            worst[j]=std::max(worst[j],four[j]*gain/(20.+after));
            end[j]+=w*x;end4[j]+=w*x4;
            high[j]=std::max(high[j],x);
        }
    }
    for(size_t j=0;j<6;++j) {
        out.trace[j]=sum[j]/heads;
        out.trace[6+j]=std::sqrt(std::sqrt(four[j]/heads));
        out.trace[12+j]=std::sqrt(std::sqrt(worst[j]));
        out.trace[18+j]=end[j];
        out.trace[24+j]=std::sqrt(std::sqrt(end4[j]));
        out.trace[30+j]=high[j];
    }
    return out;
}
}
