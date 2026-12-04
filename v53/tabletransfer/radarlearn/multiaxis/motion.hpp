#pragma once
#include "hands_s.hpp"
#include <stdexcept>

namespace chart_radar::v53::multiaxis {
namespace f=fingering;
constexpr size_t axes=5, channels=3, count=axes*channels;
using Work=std::array<double,count>;
struct Row { double t; unsigned keys; };

struct FingerCosts {
    double pivot=0., surprise=0., separation=0.;
};
struct Hand {
    unsigned prior=0, before=0, seen[16]{}, pairs[16][16]{};
    double last=-1.;
    FingerCosts strike(double t,unsigned grip) {
        FingerCosts out;
        if (!grip) return out;
        if (prior) {
            unsigned same=prior&grip, add=grip&~prior, release=prior&~grip;
            if (add && release) {
                // Read the same local pivot/separation geometry as the S physical hand.
                f::Hand hand;
                hand.before=before; hand.prior=prior; hand.last=last;
                const auto physical=hand.act(t,grip,false,false,1.,1.);
                out.pivot=.24*physical[f::Pivot];
                const double unknown=seen[prior]?1.-double(pairs[prior][grip])/seen[prior]:0.;
                out.surprise=unknown*out.pivot;
                out.separation=.24*physical[f::Separate]*(same || before!=grip);
            }
            ++seen[prior]; ++pairs[prior][grip];
        }
        before=prior; prior=grip; last=t;
        return out;
    }
};

inline Work play(const std::vector<Row>& rows, const f::Map& map) {
    Work load{},total{};
    Hand hands[2];
    std::array<double,7> keyTime{};
    keyTime.fill(-1.);
    double last=0., priorGap=0.;
    unsigned prev=0, prevPrev=0;
    for (const auto& row:rows) {
        unsigned keys=row.keys;
        if (!keys || keys>127 || (prev && row.t<=last))
            throw std::runtime_error("invalid SP keyboard onset");
        const double gap=row.t-last;
        const double carry=prev?std::exp(-gap/.24):0.;
        const double close=carry*carry*carry*carry;
        unsigned n=f::count(keys),nPrev=f::count(prev),common=f::count(keys&prev);
        Work impulse{};
        bool both=map.hand[keys][0] && map.hand[keys][1];
        impulse[0]=n;
        impulse[1]=prev && !common ? std::sqrt(double(n*nPrev)) : 0.;
        impulse[2]=prev && !common && both ? n : 0.;
        for (unsigned side=0;side<2;++side) {
            auto costs=hands[side].strike(row.t,map.hand[keys][side]);
            impulse[3]=std::hypot(impulse[3],costs.pivot);
            impulse[4]=std::hypot(impulse[4],costs.surprise);
            impulse[5]=std::hypot(impulse[5],costs.separation);
        }
        if (prev && !common) {
            impulse[6]=close;
            impulse[7]=prevPrev && !(prevPrev&(prev|keys)) ? close*std::exp(-priorGap/.06):0.;
            impulse[8]=priorGap>0.?close*std::abs(gap-priorGap)/(gap+priorGap):0.;
        }
        impulse[9]=common && (n==1 || nPrev==1);
        impulse[10]=common && n>1 && nPrev>1 && keys!=prev ? std::sqrt(double(common)):0.;
        for(unsigned k=0;k<7;++k) if(keys&(1u<<k)) {
            if (n==1 && !(prev&(1u<<k)) && keyTime[k]>=0.)
                impulse[11]+=std::exp(-(row.t-keyTime[k])/.24);
            keyTime[k]=row.t;
        }
        impulse[12]=n>1 ? std::sqrt(double(n*(n-1))/2.):0.;
        if (n>1 && nPrev>1) {
            impulse[13]=keys==prev?std::sqrt(double(n)):0.;
            impulse[14]=keys!=prev?std::sqrt(double(f::count(keys^prev))):0.;
        }
        for (size_t k=0;k<count;++k) {
            load[k]=load[k]*carry+impulse[k];
            total[k]+=f::fourth(load[k]/.24);
        }
        prevPrev=prev;prev=keys;last=row.t;priorGap=gap;
    }
    for (auto& x:total) x=rows.empty()?0.:f::root(x/rows.size());
    return total;
}

inline Work measure(const std::vector<Row>& rows) {
    Work mean{};
    static const auto maps=[] {
        std::vector<f::Map> out;
        for (const auto order:f::orders)
            for (bool pad:{false,true}) out.emplace_back(order,pad);
        return out;
    }();
    // Only the hand geometry for NOTES co-strikes and TECH changes across maps.
    // Identical channels use the same value by construction.
    for (const auto& map:maps) {
        const auto work=play(rows,map);
        for (size_t j=0;j<count;++j) mean[j]+=work[j]/maps.size();
    }
    return mean;
}
}
