#pragma once
#include <algorithm>
#include <array>
#include <cmath>

// Input and output use export53's detail order. No title, grade, MD5 or lamp
// estimate participates in scoring. This stage changes attribution only.
namespace chart_radar::v53::study {
using Axes = std::array<double,8>;
enum AxisIndex { Notes, Tech, Delay, Jack, Chord, Stamina, Scratch, Soflan };
constexpr std::array<int,6> primary{Notes,Tech,Delay,Jack,Chord,Scratch};

struct Evidence {
    double keys, fresh, changes, scratch, scratchRepeat, platterTogether, scratchHold;
    double mini, coupled, residual, split, distributed, repeated, keySpan;
};

inline double sustainedRate(double four, double upperTenth, double twelve) {
    return .55*four + .30*upperTenth + .15*twelve;
}

inline Axes attribute(const Axes& original, const Evidence& e) {
    auto scores = original;
    const double keys = std::max(1., e.keys);
    const double mini = e.mini / keys;
    const double grip = e.changes / keys;
    const double fresh = std::clamp(e.fresh / keys, 0., 1.);

    // Two to four strikes with moving companions get JACK credit. Recurring
    // changes of grip provide competing evidence without removing the anchor.
    scores[Jack] *= 1. + 1.55*mini / (mini + .23 + .80*grip*grip);
    scores[Notes] *= 1. + 1.75*fresh*fresh*fresh / (1. + 3.*grip + 3.*mini);
    const double confirmed = grip * e.coupled / keys;
    scores[Chord] *= 1. + confirmed / (confirmed + .55*.55);

    // Split pressure comes from keyboard-only events at their original times.
    const double splitFraction = e.split / std::max(1., e.split + e.distributed + e.repeated);
    scores[Delay] *= 1. + 1.05*splitFraction;
    const double platter = (e.scratch + e.scratchRepeat
        + std::sqrt(e.scratch*(e.platterTogether + e.scratchHold))) / keys;
    scores[Scratch] *= 1. + .95*platter / (platter + .32);
    scores[Tech] *= .75 + .25*e.residual;

    double before = 0., after = 0.;
    for (int axis : primary) {
        before = std::max(before, original[axis]);
        after = std::max(after, scores[axis]);
    }
    // A four-second motion summary needs a full window for full influence.
    // A verified secondary demand can keep part of its previous magnitude
    // when normalization around a new winner would otherwise erase it.
    const double window = std::clamp(e.keySpan/4., 0., 1.);
    const double support = window*window*(3.-2.*window);
    const std::array<double,8> secondary{fresh, 0., splitFraction, mini/(mini+.23),
        confirmed/(confirmed+.55*.55), 0., platter/(platter+.32), 0.};
    if (after > 0.) {
        for (int axis : primary) {
            const double candidate = (scores[axis]/after)*before;
            const double retained = .65*secondary[axis]*std::max(0.,original[axis]-candidate);
            scores[axis] = original[axis] + support*(candidate+retained-original[axis]);
        }
        // Blending an incomplete window can temporarily lower both winners.
        // Preserve the original unit for this classification-only experiment.
        double peak = 0.;
        for (int axis : primary) peak=std::max(peak,scores[axis]);
        for (int axis : primary) scores[axis]=std::round(100.*(scores[axis]/peak)*before)/100.;
    }
    return scores;
}
}
