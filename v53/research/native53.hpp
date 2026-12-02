#pragma once
#include "hand53.hpp"
#include "pattern53.hpp"

namespace chart_radar::v53 {
inline study::Evidence patternEvidence(const DecodedChart& chart, const RadarTempo& tempo,
                                       const std::vector<v37::Frame>& frames, const v50::Load& full,
                                       const std::array<double,10>& mini) {
    const auto hand = measureMotion(frames, chart.notes);
    const auto rate = [&](Channel ch) {
        const auto& values = hand.signal[ch];
        return study::sustainedRate(values[Max4], values[Top10], values[Max12]);
    };
    auto keyboard = full;
    double keySpan = frames.empty() ? 0. : frames.back().t;
    if (std::any_of(frames.begin(), frames.end(), [](const auto& f){return f.scratch;})) {
        // Match the recovered scratch ablation exactly, including its time origin.
        auto bare = chart;
        bare.notes.erase(std::remove_if(bare.notes.begin(), bare.notes.end(),
            [](const Note& n){return n.lane == 7;}), bare.notes.end());
        keySpan = bare.notes.empty() ? 0. : bare.notes.back().start-bare.notes.front().start;
        double main = 0.;
        keyboard = v50::measure(v37::timeline(bare, tempo, main));
    }
    return {rate(KeyHeads), rate(FreshKeys), rate(GripChanges), rate(ScratchHeads),
            rate(ScratchRepeats), rate(PlatterTogether), rate(ScratchHold),
            .50*mini[1]+.35*mini[4]+.15*mini[2], hand.coupled, hand.unclassified,
            std::round(100.*keyboard.delay)/100., keyboard.distributed, keyboard.repeated, keySpan};
}
}
