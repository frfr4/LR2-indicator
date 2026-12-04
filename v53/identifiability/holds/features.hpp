#pragma once
#include "../events/events.hpp"
#include "hands_s.hpp"
#include <iomanip>

namespace hold_study {
using namespace chart_radar::event_sidecar;
namespace hand = chart_radar::v53::fingering;
using Features = std::array<double,10>;

inline Features measure(const std::vector<Edge>& edges, const hand::Map& map, bool controller, bool retain) {
    Features out{};
    unsigned heads = 0;
    for (const auto& edge : edges) heads += hand::count(edge.heads);
    if (!heads) return out;
    // A release has an effect on the next stroke of this finger only.
    std::array<std::array<double,4>,2> lastRelease;
    for (auto& h : lastRelease) h.fill(-1.);
    unsigned processed = 0;
    double prior = edges.front().t;
    for (const auto& edge : edges) {
        const unsigned before = retain ? edge.heldBefore : 0;
        const unsigned release = retain ? edge.releases : 0;
        const unsigned pinned = before & ~release;
        const unsigned n = hand::count(edge.heads);
        const double dt = edge.t - prior;
        prior = edge.t;
        if (dt < 0.) throw std::runtime_error("event time reversal");
        out[0] += dt * hand::count(before);
        double workload = 0.;
        for (unsigned h=0; h<2; ++h) {
            const unsigned grip = map.hand[edge.heads & 127][h];
            const unsigned occupied = map.hand[pinned & 127][h];
            const unsigned freed = map.hand[release & 127][h];
            const unsigned taps = hand::count(grip);
            const unsigned fixed = hand::count(occupied);
            const double simultaneous = fixed * taps;
            unsigned adjacent = 0;
            for (unsigned f=0; f<4; ++f) {
                const unsigned bit = 1U << f;
                if (freed & bit) lastRelease[h][f] = edge.t;
                if (!(grip & bit)) continue;
                adjacent += hand::count(occupied & ((bit<<1)|(bit>>1)));
                if (lastRelease[h][f] >= 0.) {
                    out[6] += std::exp(-(edge.t-lastRelease[h][f])/.24);
                    lastRelease[h][f] = -1.;
                }
            }
            const double pivot = fixed * taps * (taps ? taps-1 : 0) / 2.;
            const double wheel = h==0 ? (controller ? 1.70 : 1.05) *
                ((pinned & 128 ? taps : 0) + (edge.heads & 128 ? fixed : 0)) : 0.;
            const double onRelease = hand::count(freed)*taps;
            out[1] += simultaneous;
            out[2] += adjacent;
            out[3] += pivot;
            out[4] += wheel;
            out[5] += onRelease;
            workload += simultaneous + adjacent + pivot + wheel + onRelease;
        }
        if (!n) continue;
        processed += n;
        // Continuous end weighting by remaining notes at neutral gauge.
        out[7] += workload*n*double(processed)/heads;
        out[8] = std::max(out[8],workload);
        out[9] += n*workload*workload;
    }
    for (unsigned k=0; k<8; ++k) out[k] /= heads;
    out[9] = std::sqrt(out[9]/heads);
    return out;
}
}
