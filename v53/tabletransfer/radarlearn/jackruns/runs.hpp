#pragma once
#include "hands_s.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

namespace chart_radar::v53::jackruns {
namespace f=fingering;
struct Row {
    double t=0.,beat=0.,stop=0.;
    unsigned keys=0;
    // Native rows can share a rounded second while individual lanes have distinct score beats.
    std::array<double,7> beatOffset{};
};
using Rows=std::vector<Row>;
inline Rows reorder(Rows rows,const std::string& order) {
    auto sorted=order;std::sort(sorted.begin(),sorted.end());
    if(sorted!="1234567")throw std::runtime_error("invalid layout");
    for(auto& row:rows) {
        const auto old=row;
        row.keys=0;row.beatOffset={};
        for(unsigned p=0;p<7;++p) {
            const unsigned lane=unsigned(order[p]-'1');
            if(old.keys&(1u<<lane))row.keys|=1u<<p;
            row.beatOffset[p]=old.beatOffset[lane];
        }
    }
    return rows;
}

struct Geometry {
    double value[128][128][7][2]{};
    Geometry() {
        for(const auto order:f::orders)for(unsigned dev=0;dev<2;++dev) {
            const f::Map map(order,bool(dev));
            for(unsigned a=1;a<128;++a)for(unsigned b=1;b<128;++b)
                for(unsigned lane=0;lane<7;++lane)if(a&b&(1u<<lane)) {
                    const unsigned side=map.hand[1u<<lane][1]?1u:0u;
                    const auto finger=map.hand[1u<<lane][side];
                    f::Hand hand;hand.prior=map.hand[a][side];hand.last=0.;
                    const auto cost=hand.act(0.,map.hand[b][side],false,bool(dev),1.,1.);
                    const auto other=map.hand[b][side]&~finger;
                    value[a][b][lane][dev]+=(std::sqrt(double(f::count(other)))+
                                             .24*(cost[f::Separate]+cost[f::Pivot]))/6.;
                }
        }
    }
};
inline const Geometry& geometry() {static const Geometry table;return table;}
inline const std::array<std::string,24> fields={
    "count","hits","intervals","mean_ms","min_ms","peak_hz","rate","single_rate","fixed_rate",
    "changed_rate","chord_rate","kb_samehand_rate","pad_samehand_rate","adjacent_rate","bridged_rate",
    "direct_rate","mixed_rate","bridged_only_rate","cyclic_rate","noncyclic_rate","noncyclic_fixed_rate",
    "noncyclic_changed_rate","noncyclic_kb_samehand_rate","noncyclic_pad_samehand_rate"};
inline const std::array<std::string,4> prefix={"run2","run3","run4","run5p"};
struct Group {
    unsigned runs=0,hits=0,intervals=0;
    double seconds=0.,fast=0.;
    std::array<double,18> energy{};
};
struct Report {
    std::array<Group,4> groups{};
    unsigned heads=0,gaps=0,breaks=0;
    double allEnergy=0.;
};
struct Detail { unsigned lane,length,index; size_t first,last; double beatGap,effective; bool cyclic; unsigned bridges; };
struct Gap { double seconds,beat,eff; unsigned between; };

// The local reference is the larger of the existing flanking same-lane intervals.
// A tempo change without a skipped beat must not itself end a chain.
inline bool hiatus(const std::vector<Gap>& d,size_t i) {
    const auto& g=d[i];
    if(d.size()==1)return g.between>0;
    double sec=0.,beat=0.;
    if(i) {sec=d[i-1].seconds;beat=d[i-1].eff;}
    if(i+1<d.size()) {sec=std::max(sec,d[i+1].seconds);beat=std::max(beat,d[i+1].eff);}
    // Between a regular pair and a new pair, a missed local pulse is at least
    // about twice an internal spacing. 7/4 is a declared grouping tolerance.
    // The same rational 7/4 spacing can straddle a binary64 comparison after
    // divide-by-speed and subtraction of two large absolute timestamps.
    constexpr double boundary=1.75*(1.+1.e-8);
    return g.seconds>sec*boundary && g.eff>beat*boundary;
}
template<class Emit> inline Report measure(const Rows& rows,Emit emit) {
    Report out;
    std::array<std::vector<size_t>,7> lanes;
    for(size_t i=0;i<rows.size();++i) {
        const auto& r=rows[i];
        if(!std::isfinite(r.t)||!std::isfinite(r.beat)||!std::isfinite(r.stop)||
           !r.keys||r.keys>127||(i&&r.t<=rows[i-1].t)||r.stop<0.)throw std::runtime_error("invalid keyboard rows");
        out.heads+=f::count(r.keys);
        for(unsigned k=0;k<7;++k)if(r.keys&(1u<<k))lanes[k].push_back(i);
    }
    for(unsigned k=0;k<7;++k) {
        const auto& lane=lanes[k];
        std::vector<Gap> gaps;
        for(size_t i=1;i<lane.size();++i) {
            const auto& a=rows[lane[i-1]];const auto& b=rows[lane[i]];
            const double beat=(b.beat+b.beatOffset[k])-(a.beat+a.beatOffset[k]);
            if(beat< -1.e-7 || b.stop+1.e-7<a.stop)throw std::runtime_error("invalid lane beat ordering");
            gaps.push_back({b.t-a.t,beat,std::max(0.,beat+b.stop-a.stop),unsigned(lane[i]-lane[i-1]-1)});
            out.allEnergy+=f::fourth(1./(b.t-a.t));++out.gaps;
        }
        size_t begin=0;
        for(size_t end=0;end<=gaps.size();++end) {
            if(end!=gaps.size()&&!hiatus(gaps,end))continue;
            out.breaks+=end!=gaps.size();
            if(end>begin) {
                const unsigned length=unsigned(end-begin+1);
                const size_t stride=lane[begin+1]-lane[begin];
                bool cyclic=stride>1;
                unsigned bridges=0;
                for(size_t i=begin;i<end;++i) {
                    bridges+=gaps[i].between!=0;
                    if(!cyclic)continue;
                    cyclic=lane[i+1]-lane[i]==stride && rows[lane[i+1]].keys==rows[lane[begin]].keys;
                    for(size_t j=1;cyclic && j<stride;++j)
                        cyclic=rows[lane[i]+j].keys==rows[lane[begin]+j].keys &&
                               !(rows[lane[begin]].keys&rows[lane[i]+j].keys);
                }
                auto& g=out.groups[std::min(5u,length)-2];
                ++g.runs;g.hits+=length;
                for(size_t i=begin;i<end;++i) {
                    const auto& gap=gaps[i];
                    const auto a=rows[lane[i]].keys,b=rows[lane[i+1]].keys;
                    const double hz=1./gap.seconds;
                    const double unit=f::fourth(hz);
                    const auto& hand=geometry().value[a][b][k];
                    const double width=std::sqrt(.5*(f::count(a)+f::count(b)-2));
                    const std::array<double,18> action={
                        1.,double(f::count(a)==1&&f::count(b)==1),double(a==b),double(a!=b),
                        width,hand[0],hand[1],double(gap.between==0),double(gap.between!=0),
                        double(bridges==0),double(bridges>0&&bridges<length-1),double(bridges==length-1),
                        double(cyclic),double(!cyclic),double(!cyclic&&a==b),double(!cyclic&&a!=b),
                        cyclic?0.:hand[0],cyclic?0.:hand[1]};
                    for(size_t j=0;j<action.size();++j)g.energy[j]+=unit*f::fourth(action[j]);
                    ++g.intervals;g.seconds+=gap.seconds;g.fast=std::max(g.fast,hz);
                    emit(Detail{k,length,unsigned(i-begin+1),lane[i],lane[i+1],gap.beat,gap.eff,cyclic,bridges});
                }
            }
            begin=end+1;
        }
    }
    return out;
}
inline Report measure(const Rows& rows) {return measure(rows,[](const Detail&){});}
inline std::vector<std::string> names() {
    std::vector<std::string> out={"key_heads","all_return_intervals","hiatus_intervals","all_return_rate"};
    for(const auto& p:prefix)for(const auto& x:fields)out.push_back(p+"_"+x);
    return out;
}
inline std::vector<double> columns(const Report& r,double speed=1.) {
    if(!(speed>0.)||!std::isfinite(speed))throw std::runtime_error("invalid playback speed");
    const double heads=r.heads?r.heads:1.;
    std::vector<double> out={double(r.heads),double(r.gaps),double(r.breaks),speed*f::root(r.allEnergy/heads)};
    for(const auto& g:r.groups) {
        out.insert(out.end(),{double(g.runs),double(g.hits),double(g.intervals),
                   g.intervals?1000.*g.seconds/g.intervals/speed:0.,g.fast?1000./g.fast/speed:0.,g.fast*speed});
        for(double e:g.energy)out.push_back(speed*f::root(e/heads));
    }
    return out;
}
}
