// Physical input-plan measurements only; target notes and gauge recovery stay separate.
#include "hands_s.hpp"
#include <iomanip>
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>

namespace f = chart_radar::v53::fingering;

struct Press {
    double t;
    unsigned keys;
    bool scratch;
    bool focus{true};
};

struct Summary {
    std::size_t actions{};
    std::size_t keyPresses{};
    std::size_t scratches{};
    unsigned maxGrip{};
    double minSameKeyMs{-1.}; // -1 means no focus key press has a preceding same-key press.
    f::Vector mean{}, fourth{}, peak{};
};

constexpr std::array<const char*, f::Channels> channelNames{
    "rate", "return", "separate", "pivot", "turn", "chord", "skew", "wheel", "effort", "endurance"
};

std::vector<Press> readPlan() {
    std::string line;
    long long count;
    if (!std::getline(std::cin, line)) throw std::invalid_argument("missing input count");
    std::istringstream first(line);
    std::string extra;
    if (!(first >> count) || count <= 0 || (first >> extra))
        throw std::invalid_argument("input count must be one positive integer");
    std::vector<Press> rows;
    rows.reserve(static_cast<std::size_t>(count));
    bool hasFocus = false;
    for (long long i = 0; i < count; ++i) {
        if (!std::getline(std::cin, line)) throw std::invalid_argument("missing physical input row");
        std::istringstream fields(line);
        double time;
        long long keys, scratch;
        if (!(fields >> time >> keys >> scratch))
            throw std::invalid_argument("expected time_seconds keys_mask scratch [focus]");
        bool focus = true;
        if (fields >> extra) {
            if (extra != "0" && extra != "1")
                throw std::invalid_argument("focus must be 0 or 1");
            focus = extra == "1";
            if (fields >> extra) throw std::invalid_argument("unexpected field after focus");
        }
        if (!std::isfinite(time) || time < 0. || (!rows.empty() && time <= rows.back().t))
            throw std::invalid_argument("physical input times must be finite, nonnegative, and strictly increasing");
        if (keys < 0 || keys > 127 || scratch < 0 || scratch > 1 || (keys == 0 && scratch == 0))
            throw std::invalid_argument("physical input row must contain keys 0..127 and scratch 0/1, with at least one press");
        rows.push_back({time, static_cast<unsigned>(keys), scratch != 0, focus});
        hasFocus = hasFocus || focus;
    }
    if (std::cin >> extra) throw std::invalid_argument("unexpected data after physical input rows");
    if (!std::cin.eof()) throw std::runtime_error("failed to read physical input plan");
    if (!hasFocus) throw std::invalid_argument("physical input plan has no focus presses");
    return rows;
}

Summary measure(const std::vector<Press>& rows, const f::Map& map, bool controller, bool reflected) {
    Summary out;
    f::Hand hand[2]{};
    double prior = 0., wheel = 0., heads = 0.;
    std::array<double, 7> lastKey;
    lastKey.fill(-1.);
    double shortest = std::numeric_limits<double>::infinity();
    // Whole reflection exchanges the physical hands AND the turntable side.
    // It does not replace any of the six key layouts, whose turntable stays left.
    const unsigned wheelSide = reflected ? 1u : 0u;
    for (const auto& row : rows) {
        const unsigned keyCount = f::count(row.keys);
        const double n = keyCount + unsigned(row.scratch);
        if (row.focus) {
            ++out.actions;
            out.keyPresses += keyCount;
            out.scratches += unsigned(row.scratch);
            out.maxGrip = std::max(out.maxGrip, keyCount);
        }
        for (unsigned key = 0; key < 7; ++key) if (row.keys & (1u << key)) {
            // A focus press can re-use a finger last struck in the context prefix.
            if (row.focus && lastKey[key] >= 0.) shortest = std::min(shortest, row.t - lastKey[key]);
            lastKey[key] = row.t;
        }
        const double dt = row.t - prior;
        const double decay = std::exp(-dt / .24), slow = std::exp(-dt / 2.8);
        const std::array<unsigned, 2> grip{
            map.hand[row.keys][reflected ? 1 : 0],
            map.hand[row.keys][reflected ? 0 : 1]
        };
        const auto a = hand[0].act(row.t, grip[0], row.scratch && wheelSide == 0,
                                   controller, decay, slow);
        const auto b = hand[1].act(row.t, grip[1], row.scratch && wheelSide == 1,
                                   controller, decay, slow);
        f::Vector x{};
        for (unsigned j = 0; j < f::Channels; ++j) x[j] = std::hypot(a[j], b[j]);
        x[f::Skew] = std::abs(a[f::Rate] - b[f::Rate]);
        wheel *= decay;
        x[f::Wheel] += wheel * f::count(grip[wheelSide]) / .24;
        if (row.scratch) wheel += controller ? 1.70 : 1.05;
        // These are the unchanged physical-action formulas in fingering::play.
        auto cost = [](const f::Vector& v) {
            return v[f::Rate] + .34 * v[f::Endurance] + 1.20 * v[f::Return]
                + .65 * v[f::Separate] + .68 * v[f::Pivot]
                + .52 * v[f::Turn] + .42 * v[f::Chord];
        };
        x[f::Effort] = std::hypot(cost(a), cost(b)) + .17 * x[f::Skew] + .35 * x[f::Wheel];
        for (unsigned j = 0; j < f::Channels; ++j) {
            if (!std::isfinite(x[j])) throw std::overflow_error("non-finite physical hand measurement");
            if (row.focus) {
                out.mean[j] += n * x[j];
                out.fourth[j] += n * f::fourth(x[j]);
                out.peak[j] = std::max(out.peak[j], x[j]);
            }
        }
        if (row.focus) heads += n;
        prior = row.t;
    }
    if (std::isfinite(shortest)) out.minSameKeyMs = 1000. * shortest;
    if (!std::isfinite(out.minSameKeyMs)) throw std::overflow_error("same-key interval is too large for milliseconds");
    for (unsigned j = 0; j < f::Channels; ++j) {
        out.mean[j] /= heads;
        out.fourth[j] = f::root(out.fourth[j] / heads);
        if (!std::isfinite(out.mean[j]) || !std::isfinite(out.fourth[j]))
            throw std::overflow_error("non-finite physical hand summary");
    }
    return out;
}

int main() try {
    const auto rows = readPlan();
    // Measure before writing so malformed input cannot leave a partial result table.
    std::array<Summary, 24> results{};
    std::size_t i = 0;
    for (const auto* order : f::orders) for (bool controller : {false, true})
        for (bool reflected : {false, true})
            results[i++] = measure(rows, f::Map(order, controller), controller, reflected);
    std::cout << std::setprecision(17)
              << "order\tdevice\treflected\tactions\tkey_presses\tscratches\tmin_same_key_ms\tmax_grip";
    for (const auto* channel : channelNames)
        for (const auto* moment : {"mean", "fourth", "peak"})
            std::cout << '\t' << channel << '_' << moment;
    std::cout << '\n';
    i = 0;
    for (const auto* order : f::orders) for (bool controller : {false, true})
        for (bool reflected : {false, true}) {
            const auto& r = results[i++];
            std::cout << order << '\t' << (controller ? "pad" : "keys") << '\t' << unsigned(reflected)
                      << '\t' << r.actions << '\t' << r.keyPresses << '\t' << r.scratches
                      << '\t' << r.minSameKeyMs << '\t' << r.maxGrip;
            for (unsigned j = 0; j < f::Channels; ++j)
                std::cout << '\t' << r.mean[j] << '\t' << r.fourth[j] << '\t' << r.peak[j];
            std::cout << '\n';
        }
    if (!std::cout.good()) throw std::runtime_error("failed to write hand measurement");
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
