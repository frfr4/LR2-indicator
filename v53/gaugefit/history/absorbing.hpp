#pragma once
// Deterministic distributional gauge features. No chart identity or target is used.
#include "../../endingstudy/ending.hpp"
#include "gauge47.hpp"
#include <array>
#include <cmath>
#include <cstdint>
#include <limits>
#include <stdexcept>
#include <unordered_map>
#include <vector>

namespace gaugefit_absorbing {
namespace cr = chart_radar;
namespace hand = cr::v53::fingering;
using Row = ending_study::Row;
using Load = ending_study::Load;
using Pair = std::array<double,2>;
using Triple = std::array<double,3>;
using Raw = std::array<double,144>; // mode, order, device, gauge, mean/fourth/sd.
using Features = std::array<std::array<double,8>,2>;
struct Options {
    unsigned paths=16;
    double ratio=1.05;
    unsigned mode_mask=3; // bit 0 independent; bit 1 clustered.
};
struct Head {double demand;std::uint32_t independent,cluster;};
struct Diagnostics {
    std::uint64_t evaluations=0, coarseHardReentries=0;
};

inline std::uint32_t mix(std::uint32_t x) {
    x^=x>>16;x*=0x7feb352du;x^=x>>15;x*=0x846ca68bu;return x^(x>>16);
}
inline double radical(unsigned n,unsigned base) {
    double value=0.,weight=1./base;
    while(n){value+=(n%base)*weight;n/=base;weight/=base;}
    return value;
}
struct Shock {double contact,jitter;std::array<double,6> uniform;};
inline Shock shock(const std::array<double,6>& uniform) {
    std::array<double,6> x{};
    for(unsigned j=0;j<6;++j) {
        if(!(uniform[j]>0.&&uniform[j]<1.))throw std::invalid_argument("open quadrature coordinate");
        x[j]=-std::log(uniform[j]);
    }
    return {.11+.13*x[0]+.13*x[1]+.18*x[2],
             7.+11.*x[3]+9.*x[4]+11.*x[5],uniform};
}
inline std::vector<Shock> shocks(unsigned paths) {
    if(paths<16 || paths%16)throw std::invalid_argument("paths must be a positive multiple of 16");
    constexpr unsigned primes[]={2,3,5,7,11,13};
    std::vector<Shock> out;out.reserve(paths);
    for(unsigned s=0;s<paths;++s) {
        std::array<double,6> u{};
        for(unsigned j=0;j<6;++j)u[j]=radical(s+1,primes[j]);
        // Contact and timing use separate quadrature coordinates. Reusing
        // contact's shocks for timing makes BAD impossible at RANK 2/3.
        out.push_back(shock(u));
    }
    return out;
}
using ContextNodes=std::unordered_map<std::uint32_t,std::vector<Shock>>;
inline ContextNodes contexts(const std::vector<Head>& events,const std::vector<Shock>& nodes) {
    ContextNodes out;
    for(const auto& head:events) {
        if(out.count(head.cluster))continue;
        std::array<double,6> rotation{};
        for(unsigned j=0;j<6;++j)
            rotation[j]=(double(mix(head.cluster^(0x9e3779b9u*(j+1))))+.5)/4294967296.;
        auto& result=out[head.cluster];result.reserve(nodes.size());
        for(const auto& base:nodes) {
            std::array<double,6> u{};
            for(unsigned j=0;j<6;++j) {
                const double v=base.uniform[j]+rotation[j];
                u[j]=v-std::floor(v);
                if(u[j]==0.)u[j]=std::nextafter(0.,1.);
            }
            result.push_back(shock(u));
        }
    }
    return out;
}
inline unsigned permute(unsigned sample,std::uint32_t seed) {
    // Each block is a bijection. Increasing 16->32->64 preserves every
    // existing path and each head sees exactly the same shock multiset.
    const unsigned block=sample/16;
    const auto h=mix(seed^(0x9e3779b9u*(block+1)));
    const unsigned a=1+2*(h&7u),b=(h>>3)&15u;
    return 16*block+((a*(sample%16)+b)&15u);
}
inline std::vector<Head> heads(const std::vector<Row>& rows,
                               const std::vector<Load>& loads) {
    if(rows.size()!=loads.size())throw std::invalid_argument("row/load length");
    std::vector<Head> out;
    std::uint32_t ordinal=0;
    const double origin=rows.empty()?0.:rows.front().time;
    for(std::size_t i=0;i<rows.size();++i)for(unsigned side=0;side<2;++side) {
        const double n=loads[i].notes[side];
        if(n!=std::floor(n) || n<0 || n>5)throw std::invalid_argument("head multiplicity");
        const double q=hand::root(loads[i].work[side]);
        if(!std::isfinite(q)||q<0)throw std::invalid_argument("nonfinite hand demand");
        // Same-hand correlation lasts one existing fast hand recovery time.
        // It is a hypothesis, not an observed duration of player errors.
        const auto block=std::uint32_t(std::floor(std::max(0.,rows[i].time-origin)/.24));
        const auto cluster=mix(block*0x85ebca6bu+side*0xc2b2ae35u+0xa511e9b3u);
        for(unsigned k=0;k<unsigned(n);++k) {
            out.push_back({q,mix(++ordinal*0x9e3779b9u+0x63d83595u),cluster});
        }
    }
    return out;
}
inline std::vector<cr::gauge47::Threshold> thresholds(const std::vector<Head>& events,
        const ContextNodes& nodes,unsigned sample,bool clustered,int rank) {
    if(rank<0||rank>3)rank=2;
    constexpr double greatMs[]={24,30,40,60},goodMs[]={40,60,100,120};
    std::vector<cr::gauge47::Threshold> out;out.reserve(events.size());
    for(const auto& h:events) {
        const auto& s=nodes.at(h.cluster).at(permute(sample,clustered?h.cluster:h.independent));
        const double contact=h.demand*s.contact,jitter=h.demand*s.jitter;
        out.push_back({std::max(contact,jitter/greatMs[rank]),
                       std::max(contact,jitter/goodMs[rank]),contact});
    }
    return out;
}
inline std::vector<cr::gauge47::Threshold> thresholds(const std::vector<Head>& events,
        const std::vector<Shock>& nodes,unsigned sample,bool clustered,int rank) {
    return thresholds(events,contexts(events,nodes),sample,clustered,rank);
}
inline Pair outcome(const std::vector<cr::gauge47::Threshold>& events,
                     double capacity,const cr::gauge47::Rule& rule) {
    cr::gauge47::Health hp;
    int success=0;
    for(const auto& e:events) {
        if(capacity>=e.great){++success;continue;}
        if(success){hp.success(success,rule);success=0;}
        const auto j=capacity<e.contact?cr::gauge47::Miss:
                     capacity<e.good?cr::gauge47::Bad:cr::gauge47::Good;
        hp.hit(j,rule);
    }
    hp.success(success,rule);
    return {hp.easy-80.,hp.hard-2.};
}
inline Pair requirement(const std::vector<cr::gauge47::Threshold>& events,
                        double gain,const Options& options,Diagnostics* diag=nullptr) {
    if(events.empty())return {};
    if(!(options.ratio>1.))throw std::invalid_argument("capacity grid");
    double perfect=0.,lowest=std::numeric_limits<double>::infinity();
    for(const auto& x:events){perfect=std::max(perfect,x.great);if(x.contact>0.)lowest=std::min(lowest,x.contact);}
    if(perfect==0.)return {};
    const cr::gauge47::Rule rule{gain,10.};
    Pair low{},high{perfect,perfect};
    std::array<bool,2> pending{};
    bool hardPassed=false;
    // Scan to all-perfect, rather than stopping after the first successes.
    // Low-life mitigation can produce HARD pass/fail reentries.
    for(double trial=lowest*.5;;trial*=options.ratio) {
        const double c=std::min(trial,perfect);
        const auto margin=outcome(events,c,rule);if(diag)++diag->evaluations;
        if(margin[1]<0. && hardPassed){if(diag)++diag->coarseHardReentries;hardPassed=false;}
        if(margin[1]>=0.)hardPassed=true;
        for(unsigned g=0;g<2;++g) {
            if(margin[g]<0.){low[g]=c;high[g]=perfect;pending[g]=true;}
            else if(pending[g]){high[g]=c;pending[g]=false;}
        }
        if(c>=perfect)break;
    }
    // Return the first passing ladder point after the final observed failure.
    // Do not binary-search HARD: its low-life mitigation is not monotone.
    // The grid is an approximation; 1.05/1.025 controls quantify resolution.
    return high;
}
inline Triple summary(const std::vector<double>& values) {
    if(values.empty())return {};
    double sum=0.,fourth=0.;for(double x:values){sum+=x;fourth+=hand::fourth(x);}
    const double mean=sum/values.size();
    double variance=0.;for(double x:values)variance+=hand::sq(x-mean);
    return {mean,hand::root(fourth/values.size()),std::sqrt(variance/values.size())};
}
inline std::size_t index(unsigned mode,unsigned order,unsigned device,unsigned gauge,unsigned stat) {
    return ((((mode*6+order)*2+device)*2+gauge)*3+stat);
}
inline Raw measure(const std::vector<Row>& rows,int rank,const Options& options={},Diagnostics* diag=nullptr) {
    if(!options.mode_mask||(options.mode_mask&~3u))throw std::invalid_argument("mode mask");
    unsigned n=0;for(const auto& r:rows)n+=hand::count(r.keys)+unsigned(bool(r.wheel));
    Raw out{};
    for(unsigned mode=0;mode<2;++mode)if(!(options.mode_mask&(1u<<mode)))
        std::fill(out.begin()+72*mode,out.begin()+72*(mode+1),std::numeric_limits<double>::quiet_NaN());
    if(!n)return out;
    const double gain=1.2*cr::defaultGaugeTotal(n)/n;
    const auto nodes=shocks(options.paths);
    for(unsigned order=0;order<6;++order)for(unsigned device=0;device<2;++device) {
        const auto loads=ending_study::measure(rows,hand::Map(hand::orders[order],bool(device)),bool(device));
        const auto events=heads(rows,loads);
        if(events.size()!=n)throw std::runtime_error("physical hand assignment changed head count");
        const auto context=contexts(events,nodes);
        for(unsigned mode=0;mode<2;++mode) {
            if(!(options.mode_mask&(1u<<mode)))continue;
            std::array<std::vector<double>,2> cap;
            for(unsigned sample=0;sample<options.paths;++sample) {
                const auto path=thresholds(events,context,sample,mode==1,rank);
                const auto c=requirement(path,gain,options,diag);
                for(unsigned g=0;g<2;++g)cap[g].push_back(c[g]);
            }
            for(unsigned g=0;g<2;++g) {
                const auto stats=summary(cap[g]);
                for(unsigned s=0;s<3;++s)out[index(mode,order,device,g,s)]=stats[s];
            }
        }
    }
    return out;
}
inline Features transform(const Raw& raw,unsigned mode) {
    if(mode>1)throw std::invalid_argument("mode");
    for(unsigned i=72*mode;i<72*(mode+1);++i)
        if(!std::isfinite(raw[i])||raw[i]<0.)throw std::invalid_argument("uncomputed or invalid mode");
    Features out{};
    for(unsigned gauge=0;gauge<2;++gauge)for(unsigned device=0;device<2;++device) {
        double mean=0.,fourth=0.,within=0.,between=0.;
        for(unsigned order=0;order<6;++order) {
            mean+=raw[index(mode,order,device,gauge,0)]/6.;
            fourth+=hand::fourth(raw[index(mode,order,device,gauge,1)])/6.;
            within+=hand::sq(raw[index(mode,order,device,gauge,2)])/6.;
        }
        for(unsigned order=0;order<6;++order)
            between+=hand::sq(raw[index(mode,order,device,gauge,0)]-mean)/6.;
        const std::array<double,4> x{mean,hand::root(fourth),std::sqrt(within),std::sqrt(between)};
        for(unsigned s=0;s<4;++s)out[gauge][4*device+s]=std::log1p(x[s]);
    }
    return out;
}
} // namespace gaugefit_absorbing
