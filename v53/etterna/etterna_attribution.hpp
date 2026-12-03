#pragma once
#include "hand53.hpp"
#include "pattern53.hpp"
#include "pressure.hpp"
#include "etterna_weights.hpp"

namespace chart_radar::v53::etterna {
using study::Axes;

struct Inputs {
    v52::Spectra keyboard{}; // Scratch removed, original key timestamps retained.
    Motion hand{};
    std::array<double,6> mini{};
    double distributed{}, repeated{}, split{};
};

template<size_t N>
double probability(const std::array<double,N>& weights, const std::array<double,N-1>& inputs) {
    double value = weights[0];
    for(size_t i=0; i<inputs.size(); ++i) value += weights[i+1]*std::log1p(inputs[i]);
    return 1./(1.+std::exp(-std::clamp(value,-50.,50.)));
}

inline Axes classify(const Axes& current, const Inputs& input) {
    using namespace study;
    const auto& hand = input.hand.signal;
    const auto& keys = hand[KeyHeads];
    // Each column is an independently observed pressure percentile. Summaries
    // across the three scales describe simultaneous width and reused fingers.
    std::array<std::array<double,3>,8> level{};
    for(size_t width=0; width<3; ++width)
        for(size_t action=0; action<8; ++action)
            for(size_t q=0; q<3; ++q)
                level[action][q] += input.keyboard[width*40+action*5+q+1]/3.;
    std::array<double,27> keyboardFeatures{};
    size_t col=0;
    for(size_t action=1; action<8; ++action)
        for(size_t q=0; q<3; ++q)
            keyboardFeatures[col++]=level[action][q]/std::max(.01,level[0][q]);
    keyboardFeatures[col++]=keys[Max4];
    keyboardFeatures[col++]=input.repeated/std::max(1.,input.distributed);
    keyboardFeatures[col++]=input.split/std::max(1.,input.distributed);
    for(double v:{input.hand.coupled,hand[GripChanges][Max4],hand[FreshKeys][Max4]})
        keyboardFeatures[col++]=v/std::max(.01,keys[Max4]);

    std::array<double,39> jackFeatures{};
    std::copy(keyboardFeatures.begin(),keyboardFeatures.end(),jackFeatures.begin());
    col=keyboardFeatures.size();
    for(double rate:input.mini) jackFeatures[col++]=rate/std::max(.01,keys[Max4]);
    for(size_t i=0;i<Summaries;++i)
        jackFeatures[col++]=hand[Retaps][i]/std::max(1.,keys[i]);

    std::array<double,48> scratchFeatures{};
    col=0;
    for(bool relative:{true,false})
        for(int channel=ScratchHeads; channel<=ScratchHold; ++channel)
            for(int stat=Max4; stat<=Dose; ++stat)
                scratchFeatures[col++]=hand[channel][stat]/(relative?std::max(.1,keys[stat]):1.);
    const auto sum = [&](size_t i){return level[i][0]+level[i][1]+level[i][2];};
    const double companions = sum(4)/std::max(.03,sum(0));
    const double multi = -std::expm1(-companions);
    const double shared = sum(6)/std::max(.000001,sum(6)+.5*sum(7));
    const double js = probability(chordstreamWeights,keyboardFeatures)*std::min(1.,companions);
    const double notes = (.34+.66*js)*std::sqrt(multi);
    const double stream = (.34+.66*(1.-js))*(1.-.48*multi);
    Axes out = current;
    const double peak = std::max({current[Notes],current[Tech],current[Delay],current[Jack],current[Chord],current[Scratch]});
    if(peak<=0.) return out;
    const double flow = std::max(current[Notes],current[Delay]);
    const double top = std::max(notes,stream);
    out[Notes]=flow*notes/top;
    out[Delay]=std::max(flow*stream/top,current[Delay]*std::sqrt(1.-js));
    const double repeatedGroup = std::max(current[Jack],current[Chord]);
    const double chordShare = std::min(1.,companions)*shared;
    const double returning=-std::expm1(-input.mini[1]);
    const double jack=probability(jackWeights,jackFeatures)*returning;
    out[Jack]=std::max(current[Jack],peak*jack)*(1.-std::clamp(2.*chordShare-1.,0.,1.));
    out[Chord]=std::max(current[Chord],repeatedGroup*chordShare);
    // An isolated or absent platter input cannot inherit a large review likelihood.
    const auto rate=[&](Channel ch){const auto& v=hand[ch];return sustainedRate(v[Max4],v[Top10],v[Max12]);};
    const double deck = probability(platterWeights,scratchFeatures)*(-std::expm1(-rate(ScratchHeads)))*
                        std::sqrt(-std::expm1(-rate(PlatterTogether)));
    out[Scratch]=std::max(current[Scratch],peak*deck);
    // TECH already uses C's residual measurement. Keep independent tempo and
    // stamina results and the existing absolute reference scale.
    double newPeak=0.;
    for(int i:primary) newPeak=std::max(newPeak,out[i]);
    if(newPeak>0.) for(int i:primary) out[i]=std::round(100.*peak*out[i]/newPeak)/100.;
    return out;
}
}
