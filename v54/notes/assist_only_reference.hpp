#pragma once
#include "contact.hpp"

// Display-only NOTES input. The gauge continues to read the original
// Sections.actions, including its original A/B observations.
namespace chart_radar::v54::notes {
using Reading=v53::field::Reading;
using v53::countKeys;

struct Display {
    Reading reading{};
    double peak=0.,work=0.;
    bool available=false;
};

template<class Frames>
Reading assist(const Frames& keys,Reading out) {
    v53::transfer::History history;
    double last=-100.,knownWork=0.,newWork=0.;
    unsigned previous=0;
    for(const auto& row:keys) {
        const unsigned mask=unsigned(row.keys)&127u;
        if(!mask)continue;
        const double now=std::nearbyint(row.t*1.e6)*1.e-6;
        const double gap=std::max(.001,now-last);
        const double known=history.strike(now,mask);
        const int width=countKeys(mask);
        // A disjoint single-to-single transition is DELAY evidence. It
        // cannot supply the two movement assistants of the NOTES axis.
        // Keep the original clock and the original history, including
        // single fillers between genuine JS/HS chords.
        if(previous && !(mask&previous) &&
           (width>=2 || countKeys(previous)>=2)) {
            const double pace=v53::independent::recover(gap,.27);
            v53::transfer::accumulateSquare(knownWork,width*known*pace);
            v53::transfer::accumulateSquare(newWork,width*(1.-known)*pace);
        }
        last=now;previous=mask;
    }
    out[v53::transfer::A]=std::sqrt(knownWork);
    out[v53::transfer::B]=std::sqrt(newWork);
    return out;
}

template<class Frames>
Display measure(const Frames& keys,const Reading& original,double peak,double work) {
    return {assist(keys,original),peak,work,true};
}
}
