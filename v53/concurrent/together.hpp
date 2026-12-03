#pragma once
#include "fingers.hpp"

namespace chart_radar::v53::together {
using namespace independent;
using fingers::RowHit;
enum Index : size_t {
    Movement=fingers::CountFeatures, Rotation, Rhythm, Finger,
    Pressure, CountFeatures=Pressure+24
};
using Reading=std::array<double,CountFeatures>;
using Observations=std::array<Reading,Skills>;

// One state per physical key, even when the other hand strikes between returns.
struct Digit {
    double time=-100.,gap=0.,repeat=0.,attached=0.,energy=0.,phase=0.;
    unsigned shape=0;
};

// Follow a key even across intervening attacks. A continuing finger may
// alternate between two jobs while the rest of its chord is changing.
template<class Frames> void platter(Reading& out,const Frames& frames) {
    Digit digits[7];
    double previous=-100.,gap=0.,turns=0.,last=-100.,contact=0.,peak=0.;
    unsigned between=0;
    for(const auto& f:frames) {
        unsigned k=unsigned(f.keys)&127;
        if(!k && !f.scratch)continue;
        double now=std::nearbyint(f.t*1.e6)*1.e-6;
        double interval=std::max(.001,now-previous);
        double drive=recover(interval,.34)*.2/(.04+interval);
        turns*=std::exp(-(now-last)/2.8);
        if(f.scratch) {
            if(gap>0.) {
                double change=std::abs(interval-gap)/std::max(interval,gap);
                turns+=recover(interval,.38)*.2/(interval+.04)*change*recover(gap,.42)*std::sqrt(1.+between);
                out[Rhythm]=std::max(out[Rhythm],turns/2.8);
            }
            if(previous>=0.)gap=interval;
            previous=now;between=0;
        } else between+=countKeys(k);
        double overlap=0.;
        for(unsigned j=0;j<7;++j)if(k&(1u<<j)) {
            auto& a=digits[j];
            double dt=std::max(.001,now-a.time);
            double hold=recover(dt,.235);
            a.repeat=a.shape?hold*(1.+.91*a.repeat):0.;
            a.attached=a.shape?hold*(.85*a.attached+double(bool(f.scratch))):0.;
            if(a.shape && k!=a.shape) {
                double demand=hold*.16/(dt+.04)*a.repeat*a.attached*(turns/2.8);
                a.energy+=demand*demand;
                peak=std::max(peak,a.energy);
            }
            if(f.scratch && a.shape)overlap+=recover(dt,.16)*.14/(dt+.035);
            // Diagnostic only. Is the scratch interval a non-integer number
            // of pulses of a finger that has maintained its own clock?
            if(f.scratch && gap>0. && a.gap>0.) {
                double ratio=interval/dt;
                double offset=std::sin(3.141592653589793*ratio);
                double regularity=std::exp(-std::pow((a.gap-dt)/(.15*dt),2));
                a.phase+=offset*offset*regularity*std::pow(std::min(1.,ratio),4)
                         *recover(interval,.38)*recover(dt,.24);
                out[Rotation]=std::max(out[Rotation],a.phase);
            }
            if(a.shape)a.gap=dt;
            a.time=now;a.shape=k;
        }
        contact+=overlap*drive*overlap*drive;
        last=now;
    }
    out[Movement]=std::sqrt(contact);
    out[Finger]=std::sqrt(peak);
}

inline void keyboard(Observations& out,const std::vector<RowHit>& rows) {
    Digit digits[7];
    double chain[7]={};
    double prevTime=-100.,secondTime=-100.,shortRun=0.;
    double large=0.,flow=0.,wide=0.,rotation=0.;
    unsigned prev=0,second=0;
    for(const auto& row:rows) {
        unsigned k=row.keys,common=k&prev,apart=k&second&~prev;
        int n=countKeys(k),m=countKeys(prev);
        double dt=std::max(.001,row.t-prevTime);
        double speed=recover(dt,.24)*.135/(dt+.04);
        double interval=row.t-secondTime;
        double pulse=0.,alternating=0.;
        for(int j=0;j<7;++j)if(k&(1u<<j)) {
            auto& a=digits[j];
            double g=std::max(.001,row.t-a.time);
            double same=a.gap>0.?std::min(g,a.gap)/std::max(g,a.gap):1.;
            a.repeat=recover(g,.24)*(1.+a.repeat*.87);
            if(a.shape && (n==1 || k!=a.shape))
                pulse+=recover(g,.204)*.15/(.035+g)*std::log1p(a.repeat)*same*same;
            if(a.shape)a.gap=g;
            a.shape=k;a.time=row.t;
            bool back=apart&(1u<<j);
            chain[j]=back?recover(interval,.25)*(.87*chain[j]+1.):0.;
            if(back && countKeys(apart)==1 && !(n>1 && k==second))
                alternating+=std::log1p(chain[j])*recover(interval,.215)*.18/(interval+.04);
        }
        shortRun=shortRun*std::exp(-dt/.38)+alternating;
        out[Rehit][Movement]=std::max(out[Rehit][Movement],shortRun/.38);
        if(!common && prev && (n>=3 || m>=3))large+=speed*speed;
        if(!common && (n==1 || m==1))flow+=speed*speed*pulse*pulse;
        if(n>=2 && m>=2 && common && k!=prev) {
            double effort=recover(dt,.22)*.14/(dt+.035)*countKeys(k^prev);
            if(n+m>=5)wide+=effort*effort;
            if((prev&second) && !(common&second))rotation+=effort*effort;
        }
        second=prev;prev=k;secondTime=prevTime;prevTime=row.t;
    }
    out[Flow][Movement]=std::sqrt(large);
    out[Stream][Movement]=std::sqrt(flow);
    out[Grip][Movement]=std::sqrt(wide);
    out[Grip][Rotation]=std::sqrt(rotation);
}

template<class Frames,class All> Observations observe(const Frames& frames,const Motion& motion,const All& full) {
    std::vector<RowHit> rows;
    for(const auto& f:frames) {
        unsigned k=unsigned(f.keys)&127;
        if(k)rows.push_back({std::nearbyint(f.t*1.e6)*1.e-6,k});
    }
    const auto base=fingers::observe(rows,motion,full);
    Observations out{};
    for(size_t a=0;a<Skills;++a)std::copy(base[a].begin(),base[a].end(),out[a].begin());
    keyboard(out,rows);
    platter(out[Deck],full);
    // Preserve the historical 1, 4 and 12 s pressure maxima, including for a
    // short prefix. A longer chart must not change a short prefix's divisor.
    if(!rows.empty()) {
        if(rows.back().t-rows.front().t<11.5)rows.push_back({rows.front().t+11.5,0});
        const auto spectrum=v52::pressure(rows);
        for(size_t a=0;a<Deck;++a)for(size_t j=0;j<24;++j)out[a][Pressure+j]=spectrum[j*5+4];
    }
    return out;
}
}
