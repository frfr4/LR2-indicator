#pragma once
#include "notes_display.hpp"
#include "load_r.hpp"

// Research companion. Attribute general pressure only at a moving-chord
// action, while every original row still updates the hand/return histories.
// No time gap, song identity, score threshold or competing axis is a gate.
namespace chart_radar::v54::notes::event_candidate {
struct Result {
    Reading reading{};
    double peak=0.,work=0.;
    size_t groups=0,selectedGroups=0,rows=0,selectedRows=0;
};

inline double actionWeight(unsigned previous,unsigned current,double gap) {
    if(!previous || !current)return 0.;
    const int width=countKeys(current),old=countKeys(previous);
    const unsigned fresh=current&~previous,shared=current&previous;
    if(width>=2 && fresh)return 1.;
    if(!shared && (width>=2 || old>=2))
        return v53::independent::recover(std::max(.001,gap),.265);
    return 0.;
}

template<class Frames>
Result measure(const Frames& keys,const Reading& original) {
    const auto raw=v53::transfer::gestures(keys,false);
    const auto grouped=v53::transfer::gestures(keys,true);
    std::vector<double> weight(grouped.size(),0.);
    for(size_t i=1;i<grouped.size();++i) {
        const unsigned k=grouped[i].keys,p=grouped[i-1].keys;
        // Match the native independent::measure Flow impulses. A release
        // to a shared subset (135 -> 13 or 135 -> 1) has no fresh chord
        // attack or disjoint movement and supplies no NOTES attribution.
        // Chord attacks have the native unweighted jump/fresh impulse;
        // single followers exist only through moving*recover(dt,.265).
        weight[i]=actionWeight(p,k,grouped[i].t-grouped[i-1].t);
    }
    Result result{};
    result.reading=assist(keys,original);
    result.groups=grouped.size();result.rows=raw.size();
    for(double value:weight)result.selectedGroups+=value>0.;
    std::vector<double> groupTimes;
    for(const auto& row:grouped)groupTimes.push_back(row.t);
    const v53::cadence::Hands fullPressure(grouped);
    v53::articulation::Profile profile{};
    for(size_t j=0;j<8;++j) {
        v53::cadence::Series attributed;
        for(const auto& event:fullPressure.demand[j].attacks) {
            const auto at=std::lower_bound(groupTimes.begin(),groupTimes.end(),event.first);
            if(at!=groupTimes.end() && *at==event.first)
                attributed.add(event.first,event.second*weight[size_t(at-groupTimes.begin())]);
        }
        const double peak=attributed.maximum().rate,work=attributed.work();
        for(size_t k=j;k<24;k+=8) {
            const double value=v53::cadence::basis(peak,work,k/8)*v53::cadence::keyScale[k];
            result.reading[v53::together::Pressure+k]=value;
            profile[k]=value;
        }
    }
    v53::articulation::Hand hands[4]{};
    v53::independent::Effort profileWork;
    v53::cadence::Series load;
    double last=-100.;
    unsigned previous=0;
    size_t group=0;
    for(const auto& row:raw) {
        const unsigned mask=row.keys;
        const double now=row.t,dt=std::max(.001,now-last);
        while(group+1<grouped.size() && now>=grouped[group+1].t)++group;
        const double attribution=weight.empty()?0.:weight[group];
        v53::independent::Bank bank{};
        size_t hand=0;
        // The history receives excluded rows too. Removing those rows
        // would invent an adjacency or a key return that never occurred.
        for(unsigned side:{7u,15u,112u,120u})
            hands[hand++].hit(bank,now,mask&side,last,countKeys(mask)==1);
        for(auto& channel:bank)for(double& value:channel)value*=attribution;
        profileWork.add(dt,bank,countKeys(mask));
        if(attribution>0.) {
            ++result.selectedRows;
            const double fresh=countKeys(mask&~previous);
            const double occupied=std::max(countKeys(mask&7u),countKeys(mask&112u))+.5*countKeys(mask&8u);
            load.add(now,attribution*fresh*(1.+.10*occupied));
        }
        last=now;previous=mask;
    }
    size_t column=24;
    for(size_t a=1;a<4;++a)for(size_t j=0;j<40;++j)
        if(j%5!=4)profile[column++]=profileWork.peak[a][j];
    result.reading[v53::field::Unit]=v53::open_n::physicalUnit(profile);
    result.peak=load.maximum().rate;result.work=load.work();
    return result;
}
}
