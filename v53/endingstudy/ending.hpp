#pragma once
#include "hands_s.hpp"
#include "gauge_reference.hpp"
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>

namespace ending_study {
namespace hands = chart_radar::v53::fingering;
struct Row { double time; unsigned keys, wheel; };
struct Load { double notes[2], work[2]; };

// Keep the S action weights. Each hand risks only the heads assigned to it.
inline double demand(const hands::Vector& v) {
    using namespace hands;
    return v[Rate] + .34*v[Endurance] + 1.20*v[Return] + .65*v[Separate]
        + .68*v[Pivot] + .52*v[Turn] + .42*v[Chord] + .35*v[Wheel];
}

inline std::vector<Load> measure(const std::vector<Row>& rows, const hands::Map& map, bool controller) {
    std::vector<Load> loads;
    loads.reserve(rows.size());
    hands::Hand hand[2]{};
    double previous = 0.;
    for (const auto& r : rows) {
        const double dt = r.time - previous;
        const double fast = std::exp(-dt/.24), slow = std::exp(-dt/2.8);
        Load load{};
        for (int side = 0; side < 2; ++side) {
            const unsigned grip = map.hand[r.keys][side];
            const bool wheel = side == 0 && r.wheel;
            load.notes[side] = hands::count(grip) + int(wheel);
            auto action = hand[side].act(r.time, grip, wheel, controller, fast, slow);
            load.work[side] = hands::fourth(demand(action));
        }
        loads.push_back(load);
        previous = r.time;
    }
    return loads;
}

inline double ending(const std::vector<Load>& loads, double capacity, double gain, bool chronological) {
    const double c = hands::fourth(capacity);
    double gauge = 20.;
    for (const auto& load : loads) {
        double change = 0.;
        for (int side = 0; side < 2; ++side) {
            if (!load.notes[side]) continue;
            const double miss = load.work[side]/(load.work[side]+c);
            change += load.notes[side]*(gain-(4.8+gain)*miss);
        }
        gauge += change;
        if (chronological) gauge = std::clamp(gauge, 2., 100.);
    }
    // Spreading the same errors evenly over all notes gives a monotone
    // gauge trajectory. Its endpoint can be clamped just once.
    return std::clamp(gauge, 2., 100.);
}

inline double capacity(const std::vector<Load>& loads, int heads, double total, bool chronological) {
    if (total < 50.) return std::numeric_limits<double>::quiet_NaN();
    if (total == 50.) return std::numeric_limits<double>::infinity();
    const double gain = 1.2*total/heads;
    double low = 0., high = 1.;
    while (ending(loads, high, gain, chronological) < 80.) high *= 2.;
    for (int i = 0; i < 23; ++i) {
        const double mid = .5*(low+high);
        if (ending(loads, mid, gain, chronological) < 80.) low = mid;
        else high = mid;
    }
    return high;
}

inline void controls() {
    std::vector<Load> early(40, Load{{1.,0.},{hands::fourth(25.),0.}});
    early.insert(early.end(), 120, Load{{1.,0.},{hands::fourth(2.),0.}});
    auto late = early;
    std::reverse(late.begin(), late.end());
    const double ordered = capacity(late, 160, 220., true);
    if (!(ordered > capacity(early,160,220.,true))
        || std::abs(capacity(late,160,220.,false)-capacity(early,160,220.,false)) > 1.e-4
        || !(ordered > capacity(late,160,300.,true)))
        throw std::runtime_error("EASY 순서·TOTAL 대조 실패");
}

} // namespace ending_study
