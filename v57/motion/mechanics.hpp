#pragma once
#include "model44.hpp"

// Research-only, nonnegative event costs. The original row clock updates every
// finger, including rows which produce no feature impulse. No inferred rows or
// renumbered adjacency are constructed. No TOTAL, label or chart ID is accepted.
namespace chart_radar::v57::motion {
namespace v=v53;
namespace f=v::fingering;
using Features=std::array<double,6>;
inline constexpr const char* names[]={"long_return_throughput","long_return_debt",
    "repeated_grip_throughput","repeated_grip_debt","short_handoff_throughput","short_handoff_debt"};
constexpr double recovery=.24; // unchanged v53::fingering::Hand recovery time
struct Events {
    std::vector<unsigned> longReturn,shortBegin,shortEnd,core,from,to;
    size_t key_heads=0,long_reinputs=0,core_events=0,handoff_events=0;
    std::array<size_t,4> direct_run_counts{}; // 1,2,3,4+ heads, lane counted separately
};
template<class Rows> Events events(const Rows& rows) {
    Events out;
    const size_t n=rows.size();
    out.longReturn.resize(n);out.shortBegin.resize(n);out.shortEnd.resize(n);
    out.core.resize(n);out.from.resize(n);out.to.resize(n);
    for(size_t i=0;i<n;++i) {
        if(!std::isfinite(rows[i].t)||(i&&rows[i].t<=rows[i-1].t))
            throw std::runtime_error("motion rows must preserve strictly increasing onset time");
        out.key_heads+=f::count(rows[i].keys&127u);
        if(i) {
            const unsigned common=rows[i-1].keys&rows[i].keys&127u;
            if(f::count(common)>=2){out.core[i]=common;++out.core_events;}
        }
    }
    // A direct lane run contains that lane on every original keyboard row.
    // Bridged regular axes are deliberately not reclassified by this feature.
    for(unsigned lane=0;lane<7;++lane)for(size_t i=0;i<n;) {
        const unsigned bit=1u<<lane;
        if(!(rows[i].keys&bit)){++i;continue;}
        const size_t first=i;
        ++i;
        while(i<n&&(rows[i].keys&bit)) {
            // Same scale-free 7/4 skipped-pulse tolerance as the prior run
            // observer. Only flanking gaps in this original row clock enter;
            // no whole-chart median or speed-dependent second threshold.
            const double gap=rows[i].t-rows[i-1].t;
            double flank=0.;
            if(i>=2&&(rows[i-2].keys&bit))flank=rows[i-1].t-rows[i-2].t;
            if(i+1<n&&(rows[i+1].keys&bit))flank=std::max(flank,rows[i+1].t-rows[i].t);
            if(flank>0.&&gap>1.75*(1.+1.e-8)*flank)break;
            ++i;
        }
        const size_t length=i-first;
        ++out.direct_run_counts[std::min(size_t(4),length)-1];
        if(length>=4)for(size_t j=first+1;j<i;++j){out.longReturn[j]|=bit;++out.long_reinputs;}
        else if(length==2||length==3){out.shortBegin[first]|=bit;out.shortEnd[i-1]|=bit;}
    }
    // Direct adjacent 2/3-head run handoffs only. An intervening physical row is
    // retained and prevents this direct-handoff classification.
    for(size_t i=1;i<n;++i) {
        const unsigned from=out.shortEnd[i-1],to=out.shortBegin[i];
        double flank=0.;
        if(i>=2)flank=rows[i-1].t-rows[i-2].t;
        if(i+1<n)flank=std::max(flank,rows[i+1].t-rows[i].t);
        const bool local=flank>0.&&rows[i].t-rows[i-1].t<=1.75*(1.+1.e-8)*flank;
        if(from&&to&&!(from&to)&&local){out.from[i]=from;out.to[i]=to;++out.handoff_events;}
    }
    return out;
}
struct Result {Features peak{},work{},peakStart{},peakEnd{};Events observed;};
template<class Rows> Result measure(const Rows& rows,const char* order,bool controller) {
    Result result;result.observed=events(rows);
    const f::Map map(order,controller);
    f::Hand hand[2]{};
    std::array<v::cadence::Series,6> pressure;
    std::array<double,7> last{};last.fill(-1.);
    std::array<double,128> gripLast{};gripLast.fill(-1.);
    double previous=rows.empty()?0.:rows.front().t;
    unsigned previousMask=0;
    for(size_t i=0;i<rows.size();++i) {
        const auto& row=rows[i];const unsigned keys=row.keys&127u;
        const double elapsed=row.t-previous,decay=std::exp(-elapsed/recovery);
        const auto oldDebt=[&](unsigned mask) {
            double sum=0.;unsigned count=0;
            for(unsigned h=0;h<2;++h)for(unsigned finger=0;finger<4;++finger)
                if(map.hand[mask][h]&(1u<<finger)){sum+=decay*hand[h].debt[finger];++count;}
            return count?sum/count:0.;
        };
        const unsigned longKeys=result.observed.longReturn[i];
        if(longKeys) {
            double plain2=0.,debt2=0.;unsigned count=0;
            for(unsigned lane=0;lane<7;++lane)if(longKeys&(1u<<lane)) {
                if(!(last[lane]>=0.&&row.t>last[lane]))throw std::runtime_error("return lost original predecessor");
                const double throughput=recovery/(row.t-last[lane]);
                const double debt=oldDebt(1u<<lane);
                plain2+=throughput*throughput;debt2+=throughput*throughput*debt*debt;++count;
            }
            // Simultaneous lane count is separate from the per-lane speed cost.
            // Co-repeated finger coordination is the following CHORD component.
            pressure[0].add(row.t,std::sqrt(plain2/count));
            pressure[1].add(row.t,std::sqrt(debt2/count));
        }
        if(f::count(keys)>=2) {
            // A shared 2+ key core uses each core lane's actual return clock.
            // Otherwise an exact synchronized grip must itself have returned:
            // use its own previous occurrence, not the preceding foreign row.
            // This distinguishes repeated disjoint grips from fresh changing
            // grips of identical width/rate. All intervening inputs still
            // update each finger's debt. Same-hand digits share a grip.
            std::array<double,2> throughput{},burden{};
            const unsigned core=result.observed.core[i];
            const unsigned selected=core?core:(gripLast[keys]>=0.?keys:0u);
            for(unsigned lane=0;lane<7;++lane)if(selected&(1u<<lane)) {
                const unsigned bit=1u<<lane;
                const double gap=row.t-(core?last[lane]:gripLast[keys]);
                const double rate=recovery/gap;
                const unsigned side=map.hand[bit][1]?1u:0u;
                throughput[side]+=rate;burden[side]+=rate*oldDebt(bit);
            }
            pressure[2].add(row.t,std::hypot(throughput[0],throughput[1]));
            pressure[3].add(row.t,std::hypot(burden[0],burden[1]));
            gripLast[keys]=row.t;
        }
        const unsigned from=result.observed.from[i],to=result.observed.to[i];
        if(from&&to) {
            const unsigned retained=previousMask&keys&~(from|to);
            double geometry=1.;
            for(unsigned h=0;h<2;++h) {
                const double release=f::count(map.hand[from][h]),enter=f::count(map.hand[to][h]);
                geometry+=std::min(release,enter)*(1.+f::count(map.hand[retained][h]));
            }
            const double throughput=recovery/(row.t-rows[i-1].t)*std::sqrt(geometry);
            pressure[4].add(row.t,throughput);
            pressure[5].add(row.t,throughput*oldDebt(from|to|retained));
        }
        for(unsigned h=0;h<2;++h)
            hand[h].act(row.t,map.hand[keys][h],false,controller,decay,std::exp(-elapsed/2.8));
        for(unsigned lane=0;lane<7;++lane)if(keys&(1u<<lane))last[lane]=row.t;
        previous=row.t;previousMask=keys;
    }
    for(size_t j=0;j<6;++j){const auto peak=pressure[j].maximum();result.peak[j]=peak.rate;result.peakStart[j]=peak.start;result.peakEnd[j]=peak.end;result.work[j]=pressure[j].work();}
    return result;
}
}
