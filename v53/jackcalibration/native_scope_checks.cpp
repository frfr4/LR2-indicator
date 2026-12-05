// Boundary checks required by the prepared-grip attribution review.
#include "native_pressure.hpp"
#include <iostream>
#include <stdexcept>

namespace v = chart_radar::v53;
using Rows = std::vector<v::tempo_q::Sample>;
void require(bool ok, const char* why) { if (!ok) throw std::runtime_error(why); }

int main() try {
    // Both raw and prepared clocks are represented in the native observation.
    // With support covering all onsets, every field must remain bitwise equal.
    Rows full;
    for (int i = 0; i < 16; ++i) {
        full.push_back({.1 * i, 1});
        full.push_back({.1 * i + .0005, 2});
    }
    auto original = v::returns_o::observeAt(full, v::Motion{}, full, 300.)[3];
    auto changed = original;
    const auto whole = v::jack_pressure::scope(full, changed);
    require(whole.prepared_support > 0., "full-U fixture did not prepare any grip");
    require(whole.selected_rows == whole.observed_rows, "full-U fixture is incomplete");
    require(original == changed, "full-U was not the exact identity");

    for (bool before : {true, false}) {
        Rows rows;
        const unsigned masks[] = {6, 24, 96};
        for (int i = 0; i < 24; ++i) rows.push_back({.1 * i, masks[i % 3]});
        if (before) rows.push_back({20. - .0005, 2});
        for (int i = 0; i < 4; ++i) rows.push_back({20. + .1 * i, 1});
        if (!before) rows.push_back({20.3 + .0005, 2});
        auto base = v::returns_o::observeAt(rows, v::Motion{}, rows, 300.)[3];
        auto scoped = base;
        const auto count = v::jack_pressure::scope(rows, scoped);
        require(count.qualifying_returns == 3, "fixture gained an unrelated return");
        require(count.selected_rows == 4, "raw support lost a physical endpoint");
        require(count.selected_prepared_rows == 4, "prepared support lost an endpoint grip");
        require(count.prepared_support > 0., "boundary fixture did not prepare the grace grip");
        for (size_t j = 0; j < base.size(); ++j)
            if (j < v::together::Pressure || j >= v::together::Pressure + 24)
                require(base[j] == scoped[j], "scope modified a non-pressure field");
        double support = 0.;
        const auto prepared = v::returns_o::prepared(rows, &support);
        size_t representativeOnly = 0;
        for (const auto& row : prepared)
            representativeOnly += row.t >= 20. && row.t <= 20.3;
        require(representativeOnly == (before ? 3u : 4u), "expected representative-time counterexample changed");
        std::cout << "{\"check\":\"" << (before ? "grace_before_left_endpoint" : "grace_after_right_endpoint")
                  << "\",\"raw_support_rows\":" << count.selected_rows
                  << ",\"prepared_selected_rows\":" << count.selected_prepared_rows
                  << ",\"representative_only_rows\":" << representativeOnly
                  << ",\"only_pressure_modified\":true,\"pass\":true}\n";
    }
    std::cout << "{\"check\":\"full_support_native_prepared_blend_identity\",\"raw_rows\":"
              << whole.observed_rows << ",\"prepared_rows\":" << whole.prepared_rows
              << ",\"prepared_support_positive\":true,\"bitwise_identity\":true,\"pass\":true}\n";
    return 0;
} catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 2; }
