#pragma once
// Experimental JACK-only pressure attribution. This does not change the S
// observations, hand state, gain coefficients, other axes, or gauge inputs.
#include "model44.hpp"

namespace chart_radar::v53::jack_pressure {
struct Scope {
    size_t qualifying_returns = 0;
    size_t support_components = 0;
    size_t observed_rows = 0;
    size_t selected_rows = 0;
    size_t prepared_rows = 0;
    size_t selected_prepared_rows = 0;
    double prepared_support = 0.;
};

// The native independent::measure return predicate is retained verbatim in
// meaning: a prior head exists on the lane, an intact multi-key shape is not
// an isolated return, and the lane gap is < .38 s (effort.hpp:105-107).
// Each qualifying return supports [previous lane head, current lane head].
// Both endpoints and all accompaniment between them remain on the full clock.
template<class Rows>
Scope scope(const Rows& rows, field::Reading& jack) {
    struct Interval { double start, end; };
    Scope result;
    std::array<double, 7> last{};
    std::array<unsigned, 7> before{};
    std::vector<Interval> intervals;
    std::vector<double> onsetTimes;
    const auto clock = transfer::gestures(rows, false);
    for (const auto& row : clock) {
        const unsigned k = unsigned(row.keys) & 127u;
        if (!k) continue;
        const double t = std::nearbyint(row.t * 1.e6) * 1.e-6;
        const int width = countKeys(k);
        ++result.observed_rows;
        onsetTimes.push_back(t);
        for (unsigned j = 0; j < 7; ++j) if (k & (1u << j)) {
            const double gap = std::max(.001, t - last[j]);
            const bool same = before[j] == k && width >= 2;
            const bool active = before[j] && !same;
            if (active && gap < .38) {
                intervals.push_back({last[j], t});
                ++result.qualifying_returns;
            }
            last[j] = t;
            before[j] = k;
        }
    }
    std::sort(intervals.begin(), intervals.end(), [](const Interval& a, const Interval& b) {
        return a.start < b.start || (a.start == b.start && a.end < b.end);
    });
    std::vector<Interval> support;
    for (const auto& interval : intervals) {
        if (support.empty() || interval.start > support.back().end)
            support.push_back(interval);
        else support.back().end = std::max(support.back().end, interval.end);
    }
    result.support_components = support.size();
    const auto selected = [&](double t) {
        const auto it = std::upper_bound(support.begin(), support.end(), t,
            [](double now, const Interval& interval) { return now < interval.start; });
        return it != support.begin() && t <= std::prev(it)->end;
    };
    for (double t : onsetTimes) result.selected_rows += selected(t);
    const auto prepared = returns_o::prepared(rows, &result.prepared_support);
    result.prepared_rows = prepared.size();
    // A prepared grip remains indivisible. Attribute that native grip if any
    // of its original member onsets belongs to U, even when an earlier grace
    // onset places its representative timestamp just before U's left edge.
    // `prepared` only joins consecutive raw clock rows and retains the first
    // member's time, so the next representative is the exact group boundary.
    std::vector<double> preparedTimes;
    size_t member = 0;
    for (size_t g = 0; g < prepared.size(); ++g) {
        bool included = false;
        while (member < clock.size() &&
               (g + 1 == prepared.size() || clock[member].t < prepared[g + 1].t)) {
            included = selected(clock[member].t) || included;
            ++member;
        }
        if (included) preparedTimes.push_back(prepared[g].t);
    }
    result.selected_prepared_rows = preparedTimes.size();
    const auto selectedPrepared = [&](double t) {
        return std::binary_search(preparedTimes.begin(), preparedTimes.end(), t);
    };
    // Attribution over the whole input is the identity operation, including
    // the exact native prepared/raw blend and its floating-point evaluation.
    if (result.selected_rows == result.observed_rows) return result;

    // Compute every native impulse on the original full clock first. Filtering
    // these already-computed impulses cannot invent adjacent rows, reset lane
    // history, change return gaps, or erase the other hand's accompaniment.
    const auto pressure = [&](const auto& input, const auto& included) {
        const cadence::Hands full(input);
        std::array<double, 24> values{};
        for (size_t j = 0; j < 8; ++j) {
            cadence::Series attributed;
            for (const auto& impulse : full.demand[j].attacks)
                if (included(impulse.first)) attributed.add(impulse.first, impulse.second);
            const double peak = attributed.maximum().rate, work = attributed.work();
            for (size_t k = j; k < 24; k += 8)
                values[k] = cadence::basis(peak, work, k / 8) * cadence::keyScale[k];
        }
        return values;
    };
    auto values = pressure(clock, selected);
    if (result.prepared_support > 0.) {
        const auto grouped = pressure(prepared, selectedPrepared);
        for (size_t k = 0; k < 24; ++k)
            values[k] += result.prepared_support * (grouped[k] - values[k]);
    }
    for (size_t k = 0; k < 24; ++k) jack[together::Pressure + k] = values[k];
    return result;
}

template<class Rows>
double measure(const Rows& rows, double total) {
    const tempo_q::Clock clock(tempo_q::source(rows));
    if (clock.shape.size() < 2) return 0.;
    return tempo_q::integrate(clock.logRate, [&](int i) {
        auto sample = clock.shape;
        const double u = tempo_q::origin + i * tempo_q::step;
        for (auto& row : sample) row.t *= std::exp(-u);
        const auto original = returns_o::observeAt(sample, Motion{}, sample, total);
        auto jack = original[independent::Rehit];
        scope(sample, jack);
        // Keep S's existing global independentReturn gate for this candidate.
        // This audit does not repair its separate nonlocal semantic limitation.
        return tempo_q::Pair{clock.independentReturn
            ? returns_o::effortAt(independent::Rehit, jack, true) : 0., 0.};
    })[0];
}
}
