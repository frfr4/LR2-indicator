#pragma once
#include "../chordstudy/regrip.hpp"

namespace chart_radar::v53::axisroles {
using Features = std::array<double, 5>;
using Prices = std::array<double, 5>;

// A single striking finger, a shared anchor while a chord changes, and
// a synchronized grip return are different actions at the same row rate.
inline Features measure(const std::vector<chordstudy::Event>& rows,
                        const chordstudy::Geometry& geometry, double speed) {
    Features state{}, moment{};
    unsigned before = 0;
    double last = 0.;
    for (const auto& row : rows) {
        if (!row.keys || row.keys > 127 || (before && row.t <= last))
            throw std::runtime_error("invalid keyboard timeline");
        const unsigned old = fingering::count(before), now = fingering::count(row.keys);
        const unsigned shared = fingering::count(before & row.keys);
        const auto& change = geometry.byGrip[before][row.keys];
        Features impulse{};
        impulse[0] = shared && (old == 1 || now == 1);
        impulse[1] = shared == 1 && old > 1 && now > 1;
        if (shared && old > 1 && now > 1)
            impulse[2] = std::sqrt(double(shared)) + std::sqrt(double(fingering::count(before ^ row.keys))) / 2.;
        impulse[3] = change[0];
        impulse[4] = change[1];
        const double carry = before ? std::exp(-(row.t-last) / (.24*speed)) : 0.;
        for (size_t j = 0; j < state.size(); ++j) {
            state[j] = carry * (state[j] + impulse[j]);
            moment[j] += fingering::fourth(state[j] / .24);
        }
        before = row.keys;
        last = row.t;
    }
    for (auto& x : moment) if (!rows.empty()) x = fingering::root(x / rows.size());
    return moment;
}

inline std::array<double, 2> price(double jack, double chord, const Features& work,
                                  const Prices& prices, double power) {
    std::array<double, 2> result{jack, chord};
    for (size_t i = 0; i < work.size(); ++i)
        result[i < 2 ? 0 : 1] += prices[i] * std::pow(work[i], power);
    return result;
}
}
