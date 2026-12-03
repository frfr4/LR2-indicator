#pragma once
#include "exchange.hpp"

namespace chart_radar::v53::articulation {
using namespace independent;
using transfer::accord;
using transfer::Risk;
constexpr size_t Begin=transfer::CountFeatures;
enum : size_t { Attack=Begin, Carry, Energy, Dose, Shift, Unit, ReturnCarry, ReturnEnergy, CountFeatures };
using Reading=std::array<double,CountFeatures>;
using Observations=std::array<Reading,Skills>;
using Profile=std::array<double,120>;

// Learn a rhythm only when both the grip and the interval recur. Each lag
// has its own confidence. A different digit still pays its actual return.
struct Memory {
    struct Event { unsigned mask=0; double gap=0.,time=-60.; };
    Event history[64]{};
    double confidence[64]{};
    size_t pos=0;
    struct Match { double rare,fresh,shape,timing; };
    Match fit(double t,unsigned k,double dt) {
        double pattern=0.,trained=0.,hot=0.,relative=0.;
        for(int lag=0;lag<64;++lag) {
            const auto& p=history[(pos+63-lag)%64];
            if(!p.mask)break;
            const double overlap=double(countKeys(k&p.mask))/countKeys(k|p.mask);
            const double sync=accord(dt,p.gap,12.),local=recover(t-p.time,2.);
            const double sim=sync*overlap*overlap;
            confidence[lag]=sim*(1.+.86*confidence[lag]);
            trained=std::max(trained,sim*local);
            hot=std::max(hot,overlap*local);
            relative=std::max(relative,sync*local);
            pattern=std::max(pattern,confidence[lag]*recover(t-p.time,4.));
        }
        history[pos++%64]={k,dt,t};
        return {1./(1.+pattern),1.-trained,1.-hot,1.-relative};
    }
};

struct Hand {
    unsigned last=0;
    bool alone=false;
    double time=-100.;
    double lane[7]={-100.,-100.,-100.,-100.,-100.,-100.,-100.};
    double pulse[7]{},muscle[7]{},sequence[7]{};
    unsigned grip[7]{};
    transfer::History recent;
    Memory memory;

    void hit(Bank& b,double now,unsigned k,double previous,bool single) {
        if(!k)return;
        const int n=countKeys(k),m=countKeys(last);
        const auto common=k&last;
        const double dt=std::max(.001,now-time);
        const double v=.14/(dt+.04)*recover(dt,.26);
        const double known=recent.strike(now,k);
        const auto fit=memory.fit(now,k,dt);
        const double local=std::max(.035,dt),pace=.14/(local+.04)*recover(local,.27);
        double effort=0.,travel=0.,tight=0.,group=0.;
        double rapid=0.,dose=0.,debt=0.,change=0.,split=0.;
        for(int j=0;j<7;++j)if(k&(1u<<j)) {
            const double gap=std::max(.001,now-lane[j]);
            const double contact=recover(gap,.21),force=.155*contact/(.04+gap);
            const bool direct=bool(last&(1u<<j));
            muscle[j]=1.+muscle[j]*std::exp(-gap/.45);
            sequence[j]=contact*(.84*sequence[j]+1.);
            const double load=.15/(gap+.04)*recover(gap,.235);
            effort+=load;
            travel+=load*std::sqrt(double(countKeys(k^grip[j])));
            tight+=load*(direct?1.:.35);
            if(countKeys(k&grip[j])>=2)group+=load;
            rapid+=force;
            dose+=(direct?1.:.5)*force*std::log(muscle[j]);
            debt+=force*std::log1p(sequence[j]);
            if(pulse[j]>0.)
                change+=force*recover(pulse[j],.26)*(1.-accord(gap,pulse[j],12.));
            if(!direct)for(int r=0;r<7;++r)if((last&~k)&(1u<<r))
                split+=v*(std::abs(j-r)==1?1.:.3);
            lane[j]=now;pulse[j]=gap;grip[j]=k;
        }
        const auto changed=countKeys(k^last);
        const double swing=n>1 && m>1 && !common?recover(dt,.26):0.;
        const double drive=recover(dt,.26)*std::sqrt(double(n*std::max(1,m)));
        const double solo=n==1 && k==last?v:0.;
        const double stream=n==1 && m==1 && !common?v:0.;
        // Two plausible assignments of the middle key. The four half-hands
        // together count each physical key once.
        auto add=[](Row& dst,const Row& src) {
            for(size_t i=0;i<src.size();++i)dst[i]+=.5*src[i];
        };
        // One finger returns while only the opposite hand intervened.
        // Require two single-key endpoints. A full fixed chord may leave
        // just one digit on this hand in one of the two assignments.
        const double isolated=alone && single && time<previous ? solo:0.;
        add(b[0],{solo,dose,change,stream,swing*drive,isolated});
        add(b[1],{double(n),n*v,v*changed,rapid,dose,n*(1.-.68*known),
                  v*std::sqrt(double(n))*(1.-known)+split,debt});
        const double root=std::sqrt(fit.rare);
        add(b[2],{n*fit.rare,n*fit.fresh,effort*fit.rare,travel*fit.rare,tight*fit.fresh,
                  changed*pace*fit.rare,pace*n*fit.fresh,std::sqrt(double(n*m))*pace*fit.rare});
        add(b[3],{n*fit.shape,effort*fit.shape,n*root,tight*root,n*(.2+.8*fit.rare),
                  (effort+pace*std::sqrt(double(n)))*root,pace*fit.timing,group*fit.rare});
        time=now;last=k;alone=single;
    }
};

// A selective release keeps two or more fingers moving in unison while a
// previously synchronized neighbour must stop on the next pulse.
struct Release {
    double chain=0.,peak=0.;
    unsigned prev=0;
    void strike(unsigned k,double gap) {
        const unsigned keep=k&prev,lift=prev&~k;
        const int held=countKeys(keep);
        if(held>1 && lift) {
            int close=0;
            for(int j=0;j<7;++j)if(lift&(1u<<j))
                for(int r=0;r<7;++r)if((keep&(1u<<r)) && std::abs(j-r)<=2)++close;
            peak=std::max(peak,chain*(held-1)*.16/(gap+.04)*recover(gap,.2)*(1.+.15*close));
        }
        chain=k==prev?(chain+1.)*recover(gap,.3):0.;
        prev=k;
    }
};

template<class Frames> Profile keyboard(Observations& out,const Frames& frames) {
    Hand hands[4]{};
    Release release;
    Effort work;
    double last=-100.;
    for(const auto& f:frames) {
        unsigned k=f.keys&127u;
        if(!k)continue;
        const double now=std::nearbyint(f.t*1.e6)*1.e-6,dt=std::max(.001,now-last);
        Bank b{};
        int i=0;
        for(unsigned mask:{7u,15u,112u,120u})hands[i++].hit(b,now,k&mask,last,countKeys(k)==1);
        release.strike(k,dt);
        work.add(dt,b,countKeys(k));
        last=now;
    }
    const auto& action=work.peak[0];
    out[Flow][Energy]=action[23];
    out[Coordination][Attack]=release.peak;
    out[Stream][Carry]=action[16];
    out[Stream][Energy]=action[18];
    out[Rehit][Attack]=action[0];
    out[Rehit][Carry]=action[1];
    out[Rehit][Energy]=action[3];
    out[Rehit][Dose]=action[6];
    out[Rehit][Shift]=action[11];
    out[Rehit][ReturnCarry]=action[26];
    out[Rehit][ReturnEnergy]=action[28];
    Profile profile{};
    std::copy_n(out[Flow].begin()+together::Pressure,24,profile.begin());
    size_t w=24;
    for(size_t a=1;a<4;++a)for(size_t j=0;j<40;++j)
        if(j%5!=4)profile[w++]=work.peak[a][j];
    return profile;
}

template<class Frames> double wrist(const Frames& frames) {
    double prev=-100.,period=0.,pressure=0.,peak=0.;
    for(const auto& f:frames)if(f.scratch) {
        const double now=std::nearbyint(f.t*1.e6)*1.e-6;
        const double gap=std::max(.001,now-prev);
        const double diff=period>0.?1.-accord(gap,period,6.):0.;
        pressure=pressure*std::exp(-gap/2.8)+.20/(.04+gap)*recover(gap,.48)*diff;
        peak=std::max(peak,pressure/2.8);
        period=gap;prev=now;
    }
    return peak;
}

template<class Frames,class All>
Observations measure(const Frames& keys,const Motion& motion,const All& full,double total,Profile& p) {
    const auto prior=transfer::observe(keys,motion,full,total);
    Observations out{};
    for(size_t a=0;a<Skills;++a)std::copy(prior[a].begin(),prior[a].end(),out[a].begin());
    p=keyboard(out,keys);
    out[Deck][Shift]=wrist(full);
    return out;
}
}
