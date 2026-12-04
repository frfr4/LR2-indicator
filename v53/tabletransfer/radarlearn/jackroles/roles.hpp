#pragma once
#include "../jackruns/runs.hpp"
#include <cstdint>
#include <unordered_map>

namespace chart_radar::v53::jackroles {
namespace jr=jackruns;
namespace f=fingering;

enum class Revision { v1, v2 };

struct Summary {
    double short_handoff=0.,chord_core=0.,long_anchor=0.;
    unsigned short_events=0,chord_events=0,anchor_events=0;
};
struct RowSpan {
    size_t first=0,end=std::numeric_limits<size_t>::max();
    bool contains(size_t row) const {return first<=row&&row<end;}
};
struct All {
    unsigned key_heads=0;
    std::array<Summary,12> layouts{};
    Summary mean() const {
        auto result=layouts.front();
        result.short_handoff=0.;result.chord_core=0.;
        for(const auto& item:layouts) {
            result.short_handoff+=item.short_handoff/12.;
            result.chord_core+=item.chord_core/12.;
        }
        return result;
    }
};
using Weights=std::array<double,12>;

// Store shape-only fourth powers. Each device and assignment is evaluated separately.
struct Geometry {
    std::vector<f::Map> maps;
    std::array<Weights,128> core{};
    std::unordered_map<std::uint32_t,Weights> exchanges;
    Geometry() {
        for(auto order:f::orders)for(bool pad:{false,true})maps.emplace_back(order,pad);
        for(unsigned mask=1;mask<128;++mask)for(size_t c=0;c<maps.size();++c) {
            const auto& h=maps[c].hand[mask];
            const double squared=f::sq(f::count(h[0]))+f::sq(f::count(h[1]));
            core[mask][c]=squared*squared;
        }
    }
    const Weights& exchange(unsigned from,unsigned to,unsigned held) {
        const auto id=(from<<14)|(to<<7)|held;
        auto entry=exchanges.try_emplace(id);
        if(entry.second)for(size_t c=0;c<maps.size();++c) {
            const auto& map=maps[c];
            double squared=1.;
            for(unsigned hand=0;hand<2;++hand) {
                const unsigned released=f::count(map.hand[from][hand]);
                const unsigned entered=f::count(map.hand[to][hand]);
                const unsigned retained=f::count(map.hand[held][hand]);
                squared+=std::min(released,entered)*(1.+retained);
            }
            entry.first->second[c]=squared*squared;
        }
        return entry.first->second;
    }
};
inline Geometry& geometry() {static thread_local Geometry table;return table;}

// Four heads in a lane with a repeating disjoint inserted grip sequence
// can be the shadow of a pure trill. Every other non-adjacent gap must have
// a similar physical period immediately next to it in the same four heads.
inline bool supported(const jr::Rows& rows,const std::vector<size_t>& pos,size_t start,
                      unsigned target,Revision revision) {
    std::array<double,3> gap{};
    const size_t first=pos[start],stride=pos[start+1]-first;
    bool symmetric=stride>1;
    // Remove only other keys struck on every intervening physical row. A
    // true co-anchor is still measured on its own lane, with its own gaps.
    unsigned persistent=0;
    if(symmetric&&revision==Revision::v2) {
        persistent=rows[first].keys&~target;
        for(size_t j=first+1;persistent&&j<=pos[start+3];++j)persistent&=rows[j].keys;
    }
    for(size_t i=0;i<3;++i) {
        const size_t a=pos[start+i],b=pos[start+i+1];
        gap[i]=rows[b].t-rows[a].t;
        symmetric=symmetric&&b-a==stride&&rows[b].keys==rows[first].keys;
        for(size_t j=1;symmetric&&j<stride;++j)
            symmetric=rows[a+j].keys==rows[first+j].keys&&!(rows[first].keys&rows[a+j].keys&~persistent);
    }
    if(symmetric)return false;
    auto near=[](double a,double b) {return std::max(a,b)<=1.125*(1.+1.e-8)*std::min(a,b);};
    for(size_t i=0;i<3;++i) {
        if(pos[start+i+1]==pos[start+i]+1)continue;
        if((i&&near(gap[i],gap[i-1]))||(i<2&&near(gap[i],gap[i+1])))continue;
        return false;
    }
    return true;
}

enum class Kind { short_handoff,chord_core,long_anchor };
struct Event {
    Kind kind;
    size_t first,last;
    unsigned from,to,common;
    // Anchor four-hit windows have two inner rows and a 1-based ordinal
    // both within the lane and within the candidate chain before filtering.
    size_t inner_a=0,inner_b=0,lane_first=0,chain_first=0,chain_size=0;
    size_t from_end=0,to_begin=0;
};
template<class Emit>
inline All measureAllWithEvents(const jr::Rows& rows,Revision revision,RowSpan span,Emit emit) {
    All output;
    std::array<std::vector<size_t>,7> lanes;
    std::vector<std::array<unsigned,2>> begins(rows.size()),ends(rows.size());
    auto& shape=geometry();
    Weights short_energy{},chord_energy{};
    unsigned heads=0,short_events=0,chord_events=0,anchor_events=0;
    double anchor_energy=0.;
    for(size_t i=0;i<rows.size();++i) {
        const auto& row=rows[i];
        if(!std::isfinite(row.t)||!std::isfinite(row.beat)||!std::isfinite(row.stop)||
           row.stop<0.||!row.keys||row.keys>127||(i&&(row.t<=rows[i-1].t||row.stop+1.e-7<rows[i-1].stop)))throw std::runtime_error("invalid keyboard rows");
        for(const auto b:row.beatOffset)if(!std::isfinite(b))throw std::runtime_error("invalid lane beat");
        if(span.contains(i))heads+=f::count(row.keys);
        for(unsigned k=0;k<7;++k)if(row.keys&(1u<<k))lanes[k].push_back(i);
        if(!i||!span.contains(i))continue;
        const unsigned core=row.keys&rows[i-1].keys;
        if(f::count(core)<2)continue;
        ++chord_events;
        emit(Event{Kind::chord_core,i-1,i,rows[i-1].keys,row.keys,core});
        const double hz4=f::fourth(1./(row.t-rows[i-1].t));
        for(size_t c=0;c<12;++c)chord_energy[c]+=hz4*shape.core[core][c];
    }
    for(unsigned k=0;k<7;++k) {
        const auto& pos=lanes[k];
        if(pos.size()<2)continue;
        std::vector<jr::Gap> gaps;
        for(size_t i=1;i<pos.size();++i) {
            const auto& a=rows[pos[i-1]];const auto& b=rows[pos[i]];
            const double beat=b.beat+b.beatOffset[k]-(a.beat+a.beatOffset[k]);
            if(beat < -1.e-7)throw std::runtime_error("invalid lane beat ordering");
            gaps.push_back({b.t-a.t,beat,std::max(0.,beat+b.stop-a.stop),unsigned(pos[i]-pos[i-1]-1)});
        }
        auto save_short=[&](size_t first,size_t last) {
            const auto size=last-first+1;
            if(size!=2&&size!=3)return;
            begins[pos[first]][size-2]|=1u<<k;
            ends[pos[last]][size-2]|=1u<<k;
        };
        size_t block=0,chain=0;
        for(size_t i=0;i<pos.size();++i) {
            const bool end=i+1==pos.size();
            const bool pause=end||jr::hiatus(gaps,i);
            if(pause||gaps[i].between) {save_short(block,i);block=i+1;}
            if(!pause)continue;
            for(size_t j=chain;j+3<=i;++j)if(span.contains(pos[j+3])&&supported(rows,pos,j,1u<<k,revision)) {
                ++anchor_events;
                const unsigned bit=1u<<k;
                emit(Event{Kind::long_anchor,pos[j],pos[j+3],bit,bit,bit,
                           pos[j+1],pos[j+2],j+1,j-chain+1,i-chain+1});
                anchor_energy+=f::fourth(3./(rows[pos[j+3]].t-rows[pos[j]].t));
            }
            chain=i+1;
        }
    }
    for(size_t i=0;i<rows.size();++i)for(size_t j=i;j<rows.size()&&j<=i+1;++j) {
        for(unsigned a=0;a<2;++a)for(unsigned b=0;b<2;++b) {
            const auto from=ends[i][a],to=begins[j][b];
            if(!from||!to||(from&to))continue;
            const size_t start=i-(a+1),last=j+b+1;
            if(!span.contains(last))continue;
            const size_t before=j==i?i-1:i,after=j==i?j+1:j;
            const unsigned held=rows[before].keys&rows[after].keys&~(from|to);
            const auto& weights=shape.exchange(from,to,held);
            const double hz4=f::fourth(double(last-start)/(rows[last].t-rows[start].t));
            for(size_t c=0;c<12;++c)short_energy[c]+=hz4*weights[c];
            ++short_events;
            Event event{Kind::short_handoff,start,last,from,to,held};
            event.from_end=i;event.to_begin=j;
            emit(event);
        }
    }
    output.key_heads=heads;
    if(heads)for(size_t c=0;c<12;++c) {
        output.layouts[c]={f::root(short_energy[c]/heads),f::root(chord_energy[c]/heads),
                           f::root(anchor_energy/heads),short_events,chord_events,anchor_events};
    }
    return output;
}
inline All measureAll(const jr::Rows& rows,Revision revision=Revision::v2,RowSpan span={}) {
    return measureAllWithEvents(rows,revision,span,[](const Event&){});
}
// Bounds use original elapsed seconds from the first keyboard head, even
// when the caller later scales row times for an independent speed replay.
inline RowSpan elapsedSpan(const jr::Rows& rows,double begin,double end) {
    if(!std::isfinite(begin)||!std::isfinite(end)||begin<0.||end<=begin)
        throw std::runtime_error("invalid elapsed-second range");
    if(rows.empty())return {0,0};
    const double origin=rows.front().t;
    auto boundary=[&](double seconds) {
        return size_t(std::lower_bound(rows.begin(),rows.end(),seconds,[&](const auto& row,double limit){
            return row.t-origin<limit;
        })-rows.begin());
    };
    return {boundary(begin),boundary(end)};
}
inline Summary measure(const jr::Rows& rows) {return measureAll(rows).mean();}
inline Summary measure(const jr::Rows& rows,unsigned config) {return measureAll(rows).layouts.at(config);}
}

namespace chart_radar::v53::jackroles_v1 {
using jackroles::All;
using jackroles::Summary;
inline All measureAll(const jackruns::Rows& rows) {
    return jackroles::measureAll(rows,jackroles::Revision::v1);
}
inline Summary measure(const jackruns::Rows& rows) {return jackroles_v1::measureAll(rows).mean();}
inline Summary measure(const jackruns::Rows& rows,unsigned config) {
    return jackroles_v1::measureAll(rows).layouts.at(config);
}
}
