#pragma once
#include "v57_return_support.hpp"
// Installed after tempo_q::Clock/integrate are defined. Only displayed JACK
// and CHORD use this path; original observations and gauge inputs stay intact.
namespace chart_radar::v57::source {
namespace q=v53::tempo_q;
// The source is the original decoded keyboard clock. Normalize shape BEFORE
// any microsecond quantization. Legacy action observers may quantize sampled
// physical attacks internally, but always on this fixed normalized shape.
template<class Rows> q::Pair measure(const Rows& original,double total,double playbackRate=1.) {
    if(!(playbackRate>0.)||!std::isfinite(playbackRate))throw std::invalid_argument("invalid physical playback rate");
    const q::Clock clock(original);
    if(clock.shape.size()<2)return {};
    return q::integrate(clock.logRate+std::log(playbackRate),[&](int i){
        return return_support::sample(clock,q::origin+i*q::step,total);
    });
}
}
