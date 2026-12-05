#pragma once
#include "contact.hpp"

// Candidate input correction only. This does not reprice NOTES or decide the
// seven-key meaning of a genuine fast two-note stream. In particular it does
// not use DELAY, chart identity, difficulty, or a desired winning axis.
namespace chart_radar::v53::notes_input {
using field::Reading;

template<class Frames>
Reading assist(const Frames& keys,Reading out) {
    // S's A/B assistance admitted every disjoint single-key transition. The
    // transition must now supply evidence for movement involving a real chord.
    transfer::History history;
    double last=-100.,knownWork=0.,newWork=0.;
    unsigned previous=0;
    for(const auto& row:keys) {
        const unsigned mask=unsigned(row.keys)&127u;
        if(!mask)continue;
        const double now=std::nearbyint(row.t*1.e6)*1.e-6;
        const double gap=std::max(.001,now-last);
        const double known=history.strike(now,mask);
        const int width=countKeys(mask);
        if(previous && !(mask&previous) &&
           (width>=2 || countKeys(previous)>=2)) {
            const double pace=independent::recover(gap,.27);
            transfer::accumulateSquare(knownWork,width*known*pace);
            transfer::accumulateSquare(newWork,width*(1.-known)*pace);
        }
        last=now;previous=mask;
    }
    out[transfer::A]=std::sqrt(knownWork);
    out[transfer::B]=std::sqrt(newWork);
    return out;
}

template<class Frames,class All>
Reading sourceClock(const Frames& keys,const Motion& motion,const All& full,double total) {
    // Deliberately strict diagnostic: no nearby distinct attacks are grouped.
    // Sub-millisecond offsets may still be executed as a coordinated grip by a
    // human; this experiment is not a validated rule for those performances.
    const auto before=transfer::observe(keys,motion,full,total,false);
    articulation::Observations exact{};
    for(size_t a=0;a<independent::Skills;++a)
        std::copy(before[a].begin(),before[a].end(),exact[a].begin());
    const auto profile=articulation::keyboard(exact,keys);
    Reading out{};
    std::copy(exact[independent::Flow].begin(),exact[independent::Flow].end(),out.begin());
    out[field::Unit]=open_n::physicalUnit(profile);
    out[field::Gesture]=std::sqrt(field::phrases(keys).flow);
    return assist(keys,out);
}
}
