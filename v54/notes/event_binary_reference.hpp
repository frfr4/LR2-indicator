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

template<class Frames>
Result measure(const Frames& keys,const Reading& original) {
    const auto raw=v53::transfer::gestures(keys,false);
    const auto grouped=v53::transfer::gestures(keys,true);
    std::vector<bool> selected(grouped.size(),false);
    for(size_t i=1;i<grouped.size();++i) {
        const unsigned k=grouped[i].keys,p=grouped[i-1].keys;
        // Same onset eligibility as the native Flow: changing grips that
        // contain a chord, including the single fillers of JS and HS.
        selected[i]=k!=p && (countKeys(k)>=2 || countKeys(p)>=2);
    }
    if(grouped.size()>1 && selected[1] && countKeys(grouped[0].keys)>=2)selected[0]=true;
    Result result{};
    result.reading=assist(keys,original);
    result.groups=grouped.size();result.rows=raw.size();
    for(bool included:selected)result.selectedGroups+=included;
    std::vector<double> selectedTimes;
    for(size_t i=0;i<grouped.size();++i)if(selected[i])selectedTimes.push_back(grouped[i].t);
    const v53::cadence::Hands fullPressure(grouped);
    v53::articulation::Profile profile{};
    for(size_t j=0;j<8;++j) {
        v53::cadence::Series attributed;
        for(const auto& event:fullPressure.demand[j].attacks)
            if(std::binary_search(selectedTimes.begin(),selectedTimes.end(),event.first))
                attributed.add(event.first,event.second);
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
        const bool included=!selected.empty() && selected[group];
        v53::independent::Bank bank{};
        size_t hand=0;
        // The history receives excluded rows too. Removing those rows
        // would invent an adjacency or a key return that never occurred.
        for(unsigned side:{7u,15u,112u,120u})
            hands[hand++].hit(bank,now,mask&side,last,countKeys(mask)==1);
        if(!included)bank={};
        profileWork.add(dt,bank,countKeys(mask));
        if(included) {
            ++result.selectedRows;
            const double fresh=countKeys(mask&~previous);
            const double occupied=std::max(countKeys(mask&7u),countKeys(mask&112u))+.5*countKeys(mask&8u);
            load.add(now,fresh*(1.+.10*occupied));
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
