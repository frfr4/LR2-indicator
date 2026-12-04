#pragma once
#include "contact.hpp"

// Keep the action model on a shape clock. The caller's speed enters
// through a positive measure over that clock, never through a re-ranked
// grip or a second, speed-dependent conversion of the finished score.
namespace chart_radar::v53::tempo_q {
using Pair=std::array<double,2>;
constexpr double step=.0625, origin=-.5, exponent=.25, order=192.;
constexpr Pair onsetPower={2.20,1.40};
struct Sample {double t;unsigned keys;bool scratch=false;};

// Normalized coordinates: multiplying every time by c multiplies the
// median positive gap by c. Zero gaps are simultaneous, not fast repeats.
struct Clock {
    std::vector<Sample> shape;
    double logRate=0.;
    bool independentReturn=false;
    template<class Rows> explicit Clock(const Rows& keys) {
        std::vector<double> gaps;
        for(auto& f:keys)if(f.keys&127u) {
            if(!shape.empty()) {
                const double dt=f.t-shape.back().t;
                if(dt<=0.){shape.back().keys|=f.keys&127u;continue;}
                gaps.push_back(dt);
            }
            shape.push_back({f.t,f.keys&127u});
        }
        if(shape.size()<2)return;
        auto mid=gaps.begin()+gaps.size()/2;
        std::nth_element(gaps.begin(),mid,gaps.end());
        logRate=std::log(.1/ *mid);
        // Cycling disjoint chords has no lone key or adjacent re-strike.
        for(size_t j=0;j<shape.size();++j)
            if(countKeys(shape[j].keys)==1 || (j && (shape[j-1].keys&shape[j].keys)))
                independentReturn=true;
        const double first=shape.front().t,scale=std::exp(logRate);
        for(auto& r:shape)r.t=std::round((r.t-first)*scale*1.e9)*1.e-9;
    }
    Pair sample(double u,double total) const {
        auto rows=shape;
        const double stretch=std::exp(-u);
        for(auto& r:rows)r.t*=stretch;
        const auto x=returns_o::observeAt(rows,Motion{},rows,total);
        return {independentReturn?returns_o::effortAt(3,x[3],true):0.,returns_o::effortAt(4,x[4],true)};
    }
};

// Positive L^p sum, stored as a root so taking large powers cannot
// overflow even for very high rates. This is scaling for arithmetic only.
inline double add(double a,double b) {
    if(a<b)std::swap(a,b);
    return a==0.?0.:a*std::pow(1.+std::pow(b/a,order),1./order);
}
// Exact p-th mean of a linearly varying nonnegative demand on one segment.
inline double mean(double a,double b) {
    if(a<b)std::swap(a,b);
    if(a==b)return a;
    const double r=b/a;
    if(r==1.)return a;
    const double area=r==0.?1.:-std::expm1((order+1.)*std::log(r));
    return a*std::pow(area/((order+1.)*(1.-r)),1./order);
}

template<class Source> Pair integrate(double v,Source sample) {
    Pair left=sample(0),value=left;
    if(v<=origin) {
        for(size_t a=0;a<2;++a)value[a]*=std::exp(onsetPower[a]*(v-origin));
        return value;
    }
    for(int i=0;origin+i*step<v;++i) {
        const double u=origin+i*step,du=std::min(step,v-u);
        auto right=sample(i+1);
        for(size_t a=0;a<2;++a) {
            const double b=right[a]*std::exp(-exponent*step);
            const double x=left[a]+du/step*(b-left[a]);
            const double weight=std::pow(du*order*(onsetPower[a]-exponent),1./order);
            value[a]=std::exp(exponent*du)*add(value[a],weight*mean(left[a],x));
        }
        left=right;
    }
    return value;
}

template<class Rows> Pair measure(const Rows& keys,double total) {
    Clock c(keys);
    if(c.shape.size()<2)return {};
    return integrate(c.logRate,[&](int i){return c.sample(origin+i*step,total);});
}
}

// The shipped onset archive has microsecond precision. Canonicalize
// decoded rows once, before any rate sweep, to use the same source clock.
namespace chart_radar::v53::tempo_q {
template<class Frames> auto source(const Frames& frames) {
    std::vector<Sample> keys;
    keys.reserve(frames.size());
    for(auto& f:frames)if(f.keys&127u)
        keys.push_back({std::nearbyint(f.t*1.e6)*1.e-6,unsigned(f.keys)&127u});
    return keys;
}
}
namespace chart_radar::v53::returns_o {
template<class Frames,class All>
Observations observe(const Frames& keys,const Motion& motion,const All& full,double total) {
    auto out=observeAt(keys,motion,full,total);
    const auto cost=tempo_q::measure(tempo_q::source(keys),total);
    out[Rehit][field::Gesture+2]=cost[0];
    out[Grip][field::Gesture+2]=cost[1];
    return out;
}
}
