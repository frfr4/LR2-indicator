#pragma once
#include "etterna_attribution.hpp"
#include <cstdint>
#include <bitset>

namespace chart_radar::v53::attribution {
using study::Axes;
using Relative = std::array<double, 6>;
using Features = std::array<double, 38>;

struct Contacts {
    bool available = false;
    double diversity = 0., flowPeak = 0., soloPeak = 0., movingAnchor = 0., interruptedPeak = 0.;
    // 0..3 multi-key, non-overlapping movement, singles, split rhythm
    // 4..7 shared keys, chord overlap, grip changes, identical chord
    // 8..9 irregular lane intervals (all / overlapping rows)
    // 10..14 lane run, moving run, flow run, irregular and split peaks
    std::array<double, 15> signals{};
};

// Keyboard rows, independent of intervening platter-only strokes. Time is
// quantized to the microsecond precision of the preserved event archive.
template<class Frames>
Contacts contacts(const Frames& frames) {
    struct Row { int64_t us; unsigned keys; };
    std::vector<Row> rows;
    for (const auto& f : frames) {
        const unsigned mask = unsigned(f.keys) & 127u;
        if (!mask) continue;
        const int64_t us = static_cast<int64_t>(std::nearbyint(f.t * 1.e6));
        if (!rows.empty() && rows.back().us == us) rows.back().keys |= mask;
        else rows.push_back({us, mask});
    }
    Contacts result;
    result.available = true;
    if (rows.size() < 2) return result;
    auto& x = result.signals;
    const auto gap = [&](size_t i) {
        return std::max(.001, (rows[i].us - rows[i-1].us) * 1.e-6);
    };
    std::bitset<128 * 128> transitions;
    double localFlow = 0., solo = 0., interrupted = 0.;
    double total = 0., variedRun = 0., flowRun = 0., longestFlow = 0.;
    std::array<double, 7> consecutive{}, variation{}, last{}, previousGap{};
    last.fill(-1.e6);
    for (size_t i = 0; i < rows.size(); ++i) {
        const unsigned current = rows[i].keys;
        const unsigned prior = i ? rows[i-1].keys : 0;
        const auto overlap = current & prior;
        const int width = countKeys(current);
        const int other = countKeys(prior);
        const double t = rows[i].us * 1.e-6;
        const double dt = i ? gap(i) : gap(1);
        const double rate = 1. / (dt + .035);
        const double work = std::sqrt(width) * rate;
        const double recovery = 1. / (1. + std::pow(dt / .32, 4));
        total += work;
        double uneven = 0., activeVariation = 0.;
        for (int k = 0; k < 7; ++k) {
            const auto bit = 1u << k;
            if (!(current & bit)) {
                consecutive[k] = variation[k] = 0.;
                continue;
            }
            const double elapsed = std::max(.001, t - last[k]);
            if (overlap & bit) {
                // Keep a lane's uninterrupted run separate from a repeated
                // identical chord. Movement in other fingers matters here.
                const double carry = 1. / (1. + std::pow(dt / .55, 6));
                consecutive[k] = carry * consecutive[k] + recovery;
                variation[k] = carry * variation[k] + recovery * (prior != current);
                const double load = consecutive[k] * rate;
                x[10] = std::max(x[10], load);
                activeVariation = std::max(activeVariation, variation[k] * rate);
            }
            if (previousGap[k] > 0.) {
                const double ratio = std::min(elapsed, previousGap[k]) / std::max(elapsed, previousGap[k]);
                const double effort = 1. / (1. + std::pow(std::max(elapsed, previousGap[k]) / .245, 4));
                uneven = std::max(uneven, (1. - ratio) * effort);
            }
            previousGap[k] = elapsed;
            last[k] = t;
        }
        variedRun = std::max(variedRun, activeVariation);
        if (!i) continue;
        transitions.set(prior * 128 + current);
        const bool chord = width >= 2 && other >= 2;
        const double nearGap = std::max(i > 1 ? gap(i-1) : dt, i+1 < rows.size() ? gap(i+1) : dt);
        const double split = std::max(0., 1. - dt / nearGap);
        // Build and decay evidence at each contact, including when another
        // pattern occupies the rest of the song. No fixed duration buckets.
        const double memory = recovery * .92;
        localFlow = memory * (localFlow + (!overlap && std::max(width, other) >= 2));
        solo = memory * (solo + (width == 1 && current == prior));
        interrupted *= memory;
        if (i >= 2 && (overlap & rows[i-2].keys)) {
            const double priorGap = gap(i-1);
            interrupted += recovery * (1.-std::min(dt, priorGap)/std::max(dt, priorGap))
                           / (1. + std::pow(priorGap / .32, 4));
        }
        result.interruptedPeak = std::max(result.interruptedPeak, interrupted);
        result.flowPeak = std::max(result.flowPeak, localFlow);
        result.soloPeak = std::max(result.soloPeak, solo);
        if (width != other && overlap)
            result.movingAnchor = std::max(result.movingAnchor, activeVariation);
        const double weight = work * recovery;
        x[0] += work * (width >= 2);
        x[1] += weight * (!overlap && (width >= 2 || other >= 2));
        x[2] += weight * (!overlap && width == 1 && other == 1);
        x[3] += weight * (!overlap) * split;
        x[4] += weight * bool(overlap);
        x[5] += weight * (chord && overlap);
        x[6] += weight * (chord && overlap && current != prior) * countKeys(current ^ prior);
        x[7] += weight * (chord && current == prior);
        x[8] += weight * uneven;
        x[9] += weight * bool(overlap) * uneven;
        flowRun = overlap ? 0. : flowRun / (1. + std::pow(dt / .55, 6)) + recovery;
        longestFlow = std::max(longestFlow, flowRun);
        x[13] = std::max(x[13], uneven * rate);
        x[14] = std::max(x[14], !overlap ? split * rate : 0.);
    }
    result.diversity = std::min(1., (transitions.count() - 1.) / 64.);
    for (size_t j = 0; j < 10; ++j) x[j] /= total;
    x[10] = std::log1p(x[10]);
    x[11] = std::log1p(variedRun);
    x[12] = std::log1p(longestFlow);
    return result;
}

inline double peak(const Axes& scores) {
    double highest = 0.;
    for (int axis : study::primary) highest = std::max(highest, scores[axis]);
    return highest;
}

inline Features features(const Axes& base, const etterna::Inputs& in, const Contacts& timing) {
    const auto& hand = in.hand.signal;
    const auto& key = hand[KeyHeads];
    const double load = std::max(.1, key[Max4]);
    const double scale = std::max(.01, peak(base));
    // fit.py consumes 0..5 relative D axes, 6..15 broad/peak pressures,
    // 16..22 hand and device loads, and 23..37 contact-order signals.
    Features f{};
    size_t col = 0;
    for (int axis : study::primary) f[col++] = base[axis] / scale;
    const auto& p = in.keyboard;
    for (size_t action : {3, 4, 5, 6, 7}) {
        // Compare upper-tail demand with the broader distribution. Keep
        // the short maximum separate from how much of the chart carries it.
        const size_t j = action * 5;
        f[col++] = std::log1p((p[j+1] + p[j+41] + p[j+81]) /
                              std::max(.1, p[1] + p[41] + p[81]));
        f[col++] = std::log1p(p[j+4] / std::max(.1, p[4]));
    }
    f[col++] = hand[BusyHand][Top10] / load;
    f[col++] = hand[Retaps][Dose] / load;
    f[col++] = in.mini[1] / load;
    f[col++] = in.split / std::max(1., in.distributed);
    f[col++] = hand[ScratchHeads][Top10] / load;
    f[col++] = hand[KeyboardTogether][Top10] / load;
    f[col++] = hand[PlatterTogether][Top10] / load;
    std::copy(timing.signals.begin(), timing.signals.end(), f.begin() + col);
    return f;
}
}
