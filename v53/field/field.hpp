#pragma once
#include "points_k.hpp"

namespace chart_radar::v53::field {
using namespace independent;
using articulation::Risk;
using articulation::Unit;
using fingers::Results;
constexpr size_t Gesture=articulation::CountFeatures;
using Reading=std::array<double,Gesture+1>;
using Observations=std::array<Reading,Skills>;

struct Attack {
    double t=0.;
    unsigned keys=0;
};

// Measure the transitions on the keyboard clock. Pressure accumulates over
// actual actions. There is no division by song length or fixed time bin.
struct Phrases {
    Attack q{},p{},k{};
    double flow=0.,stagger=0.,stop=0.;
    void add(Attack next) {
        if(q.keys) {
            const double before=std::max(.001,p.t-q.t);
            const double dt=std::max(.001,k.t-p.t);
            const unsigned shared=p.keys&k.keys;
            const bool entered=!(q.keys&p.keys);
            if(entered && !shared && !(q.keys&k.keys)) {
                // A split across three distinct sets of fingers. A fast
                // grace note after a pause cannot supply both intervals.
                auto rate=[](double g) {return .100/(.035+g)*recover(g,.086);};
                stagger+=rate(before)*rate(dt);
            }
            if(entered && next.keys && !(k.keys&next.keys)) {
                const double after=std::max(.001,next.t-k.t);
                const double time=std::sqrt(transfer::accord(before,dt,9.)*
                                            transfer::accord(dt,after,9.));
                if(!shared) {
                    // Dense jumps/hands linked by a single note remain a
                    // moving grip when adjacent attacks share no fingers.
                    const int chords=(countKeys(q.keys)>1)+(countKeys(p.keys)>1)+
                                     (countKeys(k.keys)>1)+(countKeys(next.keys)>1);
                    if(chords>=3)flow+=time*time;
                } else if(countKeys(shared)==1) {
                    // One finger strikes twice and must stop on cue while
                    // the other fingers move. Count local changes once per
                    // central-key assignment, then average the two layouts.
                    double neighbours=0.;
                    for(unsigned mask:{7u,15u,112u,120u})if(shared&mask)
                        neighbours+=.5*countKeys((p.keys^k.keys)&mask);
                    const double force=.16/(.04+dt)*recover(dt,.195);
                    stop+=force*force*time*std::sqrt(recover(dt,.130))*(1.+neighbours);
                }
            }
        }
        q=p;p=k;k=next;
    }
};

template<class Frames> Phrases phrases(const Frames& keys) {
    Phrases result{};
    for(const auto& f:keys)if(unsigned k=f.keys&127u)
        result.add({std::nearbyint(f.t*1.e6)*1.e-6,k});
    result.add({}); // the final split needs no following attack
    return result;
}

template<class Frames,class All>
Observations observe(const Frames& keys,const Motion& motion,const All& full,double total) {
    const auto parent=articulation::observe(keys,motion,full,total);
    Observations out{};
    for(size_t a=0;a<Skills;++a)std::copy(parent[a].begin(),parent[a].end(),out[a].begin());
    const auto pressure=phrases(keys);
    out[Flow][Gesture]=std::sqrt(pressure.flow);
    out[Stream][Gesture]=std::sqrt(pressure.stagger);
    out[Rehit][Gesture]=std::sqrt(pressure.stop);
    return out;
}

// Use the same 24 physical pressure measurements and TOTAL as I/K. This
// reference is local to this reading. It never sees a competing axis.
inline double reference(const Reading& x) {
    double raw=0.;
    for(size_t j=0;j<24;++j)
        raw+=together::scale[j]*std::pow(std::log1p(x[together::Pressure+j]),2.5);
    const double knee=together::tailStart;
    const double high=raw<=knee?raw:knee-100.*std::expm1(-(raw-knee)/100.);
    const double risk=std::exp(transfer::headerSlope*x[Risk]);
    return articulation::convert(high*risk*(1.+.08*together::response(raw,720.,8)),x[Unit]);
}

inline double points(size_t a,const Reading& x) {
    articulation::Reading before{};
    std::copy_n(x.begin(),before.size(),before.begin());
    const double base=articulation::points(a,before);
    if((a!=Flow && a!=Stream && a!=Rehit) || x[Gesture]<=0.)return base;
    const double mid=a==Flow?23.:a==Stream?20.:10.;
    const double limit=a==Flow?75.:a==Stream?95.:175.;
    const double evidence=together::response(x[Gesture],mid,10)*together::response(base,500.,6);
    // The slope of limit*tanh((ref-base)/limit) is at least -1.
    // The sum is nondecreasing in base, ref and this action's evidence.
    const double room=std::max(0.,reference(x)-base);
    return std::round((base+evidence*limit*std::tanh(room/limit))*100.)/100.;
}

inline Results score(const Observations& x) {
    Results out{};
    for(size_t a=0;a<Skills;++a)out[a]=points(a,x[a]);
    return out;
}
}
