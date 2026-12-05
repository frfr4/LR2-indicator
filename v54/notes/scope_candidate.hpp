#pragma once
#include "notes_display.hpp"
#include "load_r.hpp"

// Research companion, not installed by default. It removes common NOTES
// pressure, unit and final-load contributions from separate keyboard passages
// without moving-chord evidence. Its unit uses a newly scoped profile; that
// representation requires validation beyond the isolated A/B correction.
namespace chart_radar::v54::notes::candidate {
struct Passage {size_t begin=0,end=0;bool supported=false;};
struct Result {
    Reading reading{};
    double peak=0.,work=0.;
    size_t passages=0,supported=0,rows=0,selected=0;
};

inline std::vector<Passage> passages(const std::vector<v53::fingers::RowHit>& raw,
                                   const std::vector<v53::fingers::RowHit>& prepared) {
    std::vector<Passage> out;
    size_t group=0;
    for(size_t begin=0;begin<raw.size();) {
        size_t end=begin+1;
        // The pre-existing per-lane Groups history resets after this gap.
        // This is a narrowly testable passage scope, not a new score cutoff.
        while(end<raw.size() && raw[end].t-raw[end-1].t<=1.5)++end;
        unsigned previous=0;
        bool supported=false;
        while(group<prepared.size() && prepared[group].t<raw[begin].t)++group;
        for(;group<prepared.size() && prepared[group].t<=raw[end-1].t;++group) {
            const auto mask=prepared[group].keys;
            if(previous && mask!=previous &&
               (countKeys(mask)>=2 || countKeys(previous)>=2))supported=true;
            previous=mask;
        }
        out.push_back({begin,end,supported});
        begin=end;
    }
    return out;
}

template<class Frames>
Result measure(const Frames& keys,const Reading& original,double oldPeak,double oldWork) {
    const auto raw=v53::transfer::gestures(keys,false);
    const auto prepared=v53::transfer::gestures(keys,true);
    const auto blocks=passages(raw,prepared);
    Result result{assist(keys,original),oldPeak,oldWork,blocks.size(),0,raw.size(),0};
    for(const auto& block:blocks)if(block.supported) {
        ++result.supported;result.selected+=block.end-block.begin;
    }
    // Preserve the input representation when every original passage has
    // NOTES evidence. All changes below concern genuinely excluded passages.
    if(result.selected==raw.size())return result;
    std::array<v53::cadence::Series,8> pressure;
    v53::cadence::Series load;
    v53::independent::Effort profileWork;
    double workTime=-100.;
    for(const auto& block:blocks)if(block.supported) {
        // Each slice is one contiguous ORIGINAL passage. Different slices
        // are never concatenated into a new sequence of neighbouring rows.
        std::vector<v53::fingers::RowHit> grouped;
        for(const auto& row:prepared)
            if(row.t>=raw[block.begin].t && row.t<=raw[block.end-1].t)grouped.push_back(row);
        const v53::cadence::Hands localPressure(grouped);
        for(size_t j=0;j<8;++j)
            for(const auto& event:localPressure.demand[j].attacks)pressure[j].add(event.first,event.second);
        v53::articulation::Hand hands[4]{};
        unsigned previous=0;
        double last=-100.;
        for(size_t i=block.begin;i<block.end;++i) {
            const auto& row=raw[i];
            const unsigned mask=row.keys;
            const double now=row.t;
            v53::independent::Bank bank{};
            size_t hand=0;
            for(unsigned side:{7u,15u,112u,120u})
                hands[hand++].hit(bank,now,mask&side,last,countKeys(mask)==1);
            profileWork.add(now-workTime,bank,countKeys(mask));
            workTime=now;last=now;
            const double fresh=countKeys(mask&~previous);
            const double occupied=std::max(countKeys(mask&7u),countKeys(mask&112u))+.5*countKeys(mask&8u);
            load.add(now,fresh*(1.+.10*occupied));
            previous=mask;
        }
    }
    v53::articulation::Profile profile{};
    for(size_t j=0;j<8;++j) {
        const double peak=pressure[j].maximum().rate,work=pressure[j].work();
        for(size_t k=j;k<24;k+=8) {
            const double value=v53::cadence::basis(peak,work,k/8)*v53::cadence::keyScale[k];
            result.reading[v53::together::Pressure+k]=value;
            profile[k]=value;
        }
    }
    size_t column=24;
    for(size_t a=1;a<4;++a)for(size_t j=0;j<40;++j)
        if(j%5!=4)profile[column++]=profileWork.peak[a][j];
    result.reading[v53::field::Unit]=v53::open_n::physicalUnit(profile);
    result.peak=load.maximum().rate;result.work=load.work();
    return result;
}
}
