#pragma once
#include "hands_s.hpp"
#include <stdexcept>

namespace chart_radar::v53::chordstudy {
namespace f = fingering;
using Work = std::array<double, 2>;

// Recover the static finger geometry already used by S. Timing enters once,
// below, on the actual adjacent keyboard onsets.
struct Geometry {
    Work byGrip[128][128]{};

    explicit Geometry(const f::Map& map) {
        for (unsigned before = 1; before < 128; ++before) {
            for (unsigned now = 1; now < 128; ++now) {
                if ((before & now) || f::count(before) < 2 || f::count(now) < 2) continue;
                auto& work = byGrip[before][now];
                work[0] = map.hand[now][0] && map.hand[now][1];
                for (unsigned side = 0; side < 2; ++side) {
                    f::Hand h;
                    h.prior = map.hand[before][side];
                    if (h.prior) h.last = 0.;
                    const auto a = h.act(0., map.hand[now][side], false, false, 1., 1.);
                    work[1] += .24 * (a[f::Chord] + a[f::Separate]);
                }
            }
        }
    }
};

struct Event { double t; unsigned keys; };

inline Work measure(const std::vector<Event>& keys, const Geometry& geometry, double speed) {
    if (!(speed > 0.)) throw std::runtime_error("invalid speed");
    Work state{}, moment{};
    unsigned before = 0;
    double last = 0.;
    // Fourth moment over key rows includes the rests spent on other actions.
    // Monotone under uniform acceleration: every carry and transition is
    // nonnegative and every decay factor increases when the gap shrinks.
    for (const auto& row : keys) {
        if (!row.keys || row.keys > 127 || (before && row.t <= last))
            throw std::runtime_error("expected strictly ordered, merged keyboard onsets");
        const double carry = before ? std::exp(-(row.t - last) / (.24 * speed)) : 0.;
        for (size_t j = 0; j < state.size(); ++j) {
            state[j] = carry * (state[j] + geometry.byGrip[before][row.keys][j]);
            moment[j] += f::fourth(state[j] / .24);
        }
        before = row.keys;
        last = row.t;
    }
    if (!keys.empty()) {
        for (double& x : moment) x = f::root(x / keys.size());
    }
    return moment;
}

inline double points(double chord, const Work& work, const Work& prices) {
    return std::hypot(chord, std::hypot(prices[0] * work[0], prices[1] * work[1]));
}
}
