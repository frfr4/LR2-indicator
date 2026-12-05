#pragma once
// Separate candidate: only remove pressure from distinct keyboard-head blocks
// without the original Clock's independent-return evidence. Not a physiology
// claim: 1.5 s is the existing per-lane Groups history reset constant.
#include "model44.hpp"

namespace chart_radar::v53::jack_recovery {
struct Scope {
    size_t blocks = 0;
    size_t supported_blocks = 0;
    size_t observed_rows = 0;
    size_t selected_rows = 0;
    size_t prepared_rows = 0;
    size_t selected_prepared_rows = 0;
    double prepared_support = 0.;
    bool pressure_changed = false;
};

template<class Rows>
Scope scope(const Rows& rows, field::Reading& jack) {
    const auto clock = transfer::gestures(rows, false);
    Scope result;
    result.observed_rows = clock.size();
    std::vector<bool> supported(clock.size(), false);
    for (size_t start = 0; start < clock.size();) {
        size_t end = start + 1;
        while (end < clock.size() && clock[end].t - clock[end - 1].t <= 1.5) ++end;
        ++result.blocks;
        bool evidence = false;
        if (end - start >= 2) {
            for (size_t i = start; i < end; ++i)
                evidence = evidence || countKeys(clock[i].keys) == 1 ||
                    (i > start && (clock[i - 1].keys & clock[i].keys));
        }
        if (evidence) {
            ++result.supported_blocks;
            for (size_t i = start; i < end; ++i) supported[i] = true;
            result.selected_rows += end - start;
        }
        start = end;
    }
    std::vector<double> rawTimes;
    for (size_t i = 0; i < clock.size(); ++i)
        if (supported[i]) rawTimes.push_back(clock[i].t);
    const auto rawSelected = [&](double t) {
        return std::binary_search(rawTimes.begin(), rawTimes.end(), t);
    };
    const auto prepared = returns_o::prepared(rows, &result.prepared_support);
    result.prepared_rows = prepared.size();
    std::vector<double> preparedTimes;
    size_t member = 0;
    for (size_t g = 0; g < prepared.size(); ++g) {
        bool included = false;
        while (member < clock.size() &&
               (g + 1 == prepared.size() || clock[member].t < prepared[g + 1].t)) {
            included = supported[member] || included;
            ++member;
        }
        if (included) preparedTimes.push_back(prepared[g].t);
    }
    result.selected_prepared_rows = preparedTimes.size();
    // A single block has exactly the original Clock's gate (or too few rows
    // to score). Preserve its whole Reading, including an unsupported block
    // whose original final JACK is already gated to zero.
    if (result.blocks <= 1 || result.selected_rows == result.observed_rows) return result;
    const auto groupedSelected = [&](double t) {
        return std::binary_search(preparedTimes.begin(), preparedTimes.end(), t);
    };
    const auto pressure = [&](const auto& input, const auto& included) {
        const cadence::Hands original(input);
        std::array<double, 24> values{};
        for (size_t j = 0; j < 8; ++j) {
            cadence::Series attributed;
            for (const auto& impulse : original.demand[j].attacks)
                if (included(impulse.first)) attributed.add(impulse.first, impulse.second);
            const double peak = attributed.maximum().rate, work = attributed.work();
            for (size_t k = j; k < 24; k += 8)
                values[k] = cadence::basis(peak, work, k / 8) * cadence::keyScale[k];
        }
        return values;
    };
    auto values = pressure(clock, rawSelected);
    if (result.prepared_support > 0.) {
        const auto grouped = pressure(prepared, groupedSelected);
        for (size_t k = 0; k < 24; ++k)
            values[k] += result.prepared_support * (grouped[k] - values[k]);
    }
    for (size_t k = 0; k < 24; ++k) {
        result.pressure_changed = result.pressure_changed || jack[together::Pressure + k] != values[k];
        jack[together::Pressure + k] = values[k];
    }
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
        return tempo_q::Pair{clock.independentReturn
            ? returns_o::effortAt(independent::Rehit, jack, true) : 0., 0.};
    })[0];
}
}
