#pragma once
#include "../../identifiability/events/events.hpp"
#include "hands_s.hpp"
#include <numeric>
#include <stdexcept>

namespace endurance_study {
namespace f=chart_radar::v53::fingering;
namespace es=chart_radar::event_sidecar;
inline constexpr std::array<double,3> rates={12.,24.,48.};
struct Step {double dt,work;};
struct Side {std::vector<Step> steps; double trailing=0.;};
using Play=std::array<Side,2>;
using Totals=std::array<std::array<double,4>,3>;
using Features=std::array<double,48>;

inline Play impulses(const std::vector<es::Edge>& edges, const f::Map& map, bool controller) {
    Play out;
    if (edges.empty()) return out;
    for (auto& v:out) v.steps.reserve(edges.size());
    std::array<double,2> last{};
    double prior=edges.front().t;
    f::Hand hands[2];
    const double wheel=controller?1.7:1.05;
    for (const auto& e:edges) {
        const double elapsed=e.t-prior;
        prior=e.t;
        const unsigned pinned=e.heldBefore&~e.releases;
        const double fast=std::exp(-elapsed/.24),slow=std::exp(-elapsed/2.8);
        for (unsigned side=0;side<2;++side) {
            const auto grip=map.hand[e.heads&127u][side];
            const bool scratch=side==0 && (e.heads&128u);
            const auto a=hands[side].act(e.t,grip,scratch,controller,fast,slow);
            const auto down=f::count(grip);
            const auto occupied=f::count(map.hand[pinned&127u][side]);
            // Contacts, existing S local movement costs converted back from
            // the 0.24 s unit, and pinned-finger contact pairs from holds.
            const double stroke=down+wheel*scratch;
            const double local=1.20*a[f::Return]+.65*a[f::Separate]+.68*a[f::Pivot]+
                               .52*a[f::Turn]+.42*a[f::Chord]+.35*a[f::Wheel];
            const double held=occupied*down+wheel*(scratch*occupied+
                                    (side==0 && (pinned&128u)?down:0u));
            if (down || scratch) {
                auto& steps=out[side].steps;
                const double interval=steps.empty()?0.:e.t-last[side];
                steps.push_back({interval,stroke+.24*local+held});
                last[side]=e.t;
            }
        }
    }
    for (unsigned side=0;side<2;++side)
        if (!out[side].steps.empty()) out[side].trailing=edges.back().t-last[side];
    return out;
}

inline std::vector<size_t> permutation(size_t length) {
    std::vector<size_t> index(length);
    std::iota(index.begin(),index.end(),size_t(0));
    // Chart identity and lane placement never choose the null control.
    // Preserve the initial zero-gap event. Shuffle all later (own-hand interval, work) pairs.
    std::mt19937_64 gen(0x5345414d5f374b31ULL);
    for (size_t end=length;end>2;--end) {
        const uint64_t width=end-1;
        const uint64_t reject=(uint64_t(0)-width)%width;
        uint64_t sample;
        do { sample=gen(); } while (sample<reject);
        std::swap(index[end-1],index[1+sample%width]);
    }
    return index;
}

inline Totals debt(const Play& play, bool shuffled=false) {
    std::array<std::array<double,2>,3> current{},peak{};
    for (size_t hand=0;hand<play.size();++hand) {
        const auto& side=play[hand];
        const auto index=shuffled?permutation(side.steps.size()):std::vector<size_t>{};
        for (size_t i=0;i<side.steps.size();++i) {
            const auto& s=side.steps[shuffled?index[i]:i];
            for (size_t r=0;r<rates.size();++r) {
                auto& d=current[r][hand];
                d=std::max(0.,d+s.work-rates[r]*s.dt);
                peak[r][hand]=std::max(peak[r][hand],d);
            }
        }
        for (size_t r=0;r<rates.size();++r)
            current[r][hand]=std::max(0.,current[r][hand]-rates[r]*side.trailing);
    }
    Totals out{};
    for (size_t r=0;r<rates.size();++r) {
        const auto [p0,p1]=std::minmax(peak[r][0],peak[r][1]);
        const auto [t0,t1]=std::minmax(current[r][0],current[r][1]);
        out[r]={p1,p0,t1,t0};
    }
    return out;
}

inline std::array<Features,2> measure(const std::vector<es::Edge>& edges) {
    std::array<Features,2> out{};
    for (unsigned dev=0;dev<2;++dev) {
        std::array<Totals,2> sum{},low{},high{};
        unsigned n=0;
        for (auto layout:f::orders) {
            auto local=impulses(edges,f::Map(layout,bool(dev)),bool(dev));
            const std::array<Totals,2> values={debt(local),debt(local,true)};
            if (n++==0) low=high=values;
            for (unsigned arm=0;arm<2;++arm) for (unsigned r=0;r<3;++r) for (unsigned k=0;k<4;++k) {
                const double val=values[arm][r][k];
                sum[arm][r][k]+=val;
                low[arm][r][k]=std::min(low[arm][r][k],val);
                high[arm][r][k]=std::max(high[arm][r][k],val);
            }
        }
        for (unsigned a=0;a<2;++a) for (unsigned r=0;r<3;++r) for (unsigned k=0;k<4;++k) {
            const size_t j=((r*2+dev)*4+k)*2;
            out[a][j]=sum[a][r][k]/n;
            out[a][j+1]=high[a][r][k]-low[a][r][k];
        }
    }
    return out;
}
}
