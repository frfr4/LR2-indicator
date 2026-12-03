#pragma once
#include "contacts.hpp"
#include "weights.hpp"

namespace chart_radar::v53::attribution {
// D supplies a reference shape and a scale. Each contact family can now
// claim its own share, including two demands in separate phrases.
inline Axes classify(const Axes& base, const etterna::Inputs& in, const Contacts& timing) {
    const double height = peak(base);
    if (height <= 0.) return base;
    const auto f = features(base, in, timing);
    const auto& t = timing.signals;
    const double moving = std::sqrt(t[0] * t[1]);
    Relative value{
        std::max(f[0], 1.26*moving),
        std::max(f[1], std::min(.70, .03*t[13] + 1.65*t[9])),
        std::max(f[2], std::min(.95, .89*std::sqrt(t[2]) + 1.2*t[3])),
        std::max(f[3], 1.24*std::tanh(std::max(0., t[11]-3.5)/1.6)),
        std::max(f[4], std::min(.98, .74*std::sqrt(t[6]) + .62*t[7])),
        f[5]
    };
    // When the onset order is missing, omit all centered timing terms and
    // shrink the correction. A local BMS can supersede this provisional view.
    const size_t used = timing.available ? f.size() : f.size() - t.size();
    const auto* coefficients = timing.available ? weights : summaryWeights;
    Relative adjustment = coefficients[0];
    for (double& a : adjustment) a *= .45;
    for (size_t j = 0; j < used; ++j) {
        const double z = std::clamp((f[j]-center[j])/spread[j], -2.5, 2.5)
                         * (j < value.size() ? .8 : 1.) / std::sqrt(double(f.size()));
        for (size_t k = 0; k < value.size(); ++k) adjustment[k] += z * coefficients[j+1][k];
    }
    for (size_t j = 0; j < value.size(); ++j)
        value[j] = std::max(.40*f[j], value[j] + (timing.available ? 1. : .65)*adjustment[j]);
    value[0] = std::max(value[0], 1.15*moving*(1.-t[4]));
    value[0] *= std::min(1., 10*f[9]);
    if (f[1] == 0.) value[1] = 0.;
    value[3] *= std::min(1., 20*(f[3]+f[18]+f[13]));
    value[4] *= std::min(1., 15*f[13]);
    value[5] *= std::min(1., 8*f[5]);

    if (timing.available) {
        // Sparse repeating figures lie outside the training distribution.
        // Interpolate from their directly measured D shape as variety rises.
        for (size_t j = 0; j < value.size(); ++j)
            value[j] = f[j] + timing.diversity * (value[j] - f[j]);
        // Repeated changes of cadence on a continuing lane can be difficult
        // even when the remaining keys repeat a predictable motif.
        value[1] = std::max(value[1], .78*(1.-std::exp(-timing.interruptedPeak/1.8)));
        // A repeating rotation of overlapping chords can return a different
        // finger at every row. It has no uninterrupted lane driving the jack.
        const double rotating = t[5]*(1.-timing.diversity)/(1.+timing.movingAnchor);
        value[3] *= 1.-.25*rotating;
        const double phases = std::min(timing.flowPeak, timing.soloPeak);
        const double mixed = .96 * (1.-std::exp(-phases/3.));
        value[0] = std::max(value[0], mixed);
        value[3] = std::max(value[3], mixed);
        // A lane held across changing chord widths is evidence for a jack
        // even in a short vocabulary of repeated shapes.
        const double anchor = 1.12*timing.movingAnchor/(120.+timing.movingAnchor);
        value[3] = std::max(value[3], anchor);
    }
    const double high = *std::max_element(value.begin(), value.end());
    if (high <= 0.) return base;
    // Preserve independently supported secondary loads after normalization.
    // A long anchor with moving accompaniment weakens the chordjack evidence.
    if (timing.available && t[4] > 0.) {
        const double grip = .94*f[4]*std::sqrt(t[5]/t[4])/(1.+timing.movingAnchor/2000.);
        value[4] = std::max(value[4], high*grip);
    }
    value[5] = std::max(value[5], high*.94*f[5]*(-std::expm1(-8.*f[20])));
    Axes out = base;
    for (size_t j = 0; j < value.size(); ++j)
        out[study::primary[j]] = std::round(100.*height*value[j]/high)/100.;
    return out;
}
}
