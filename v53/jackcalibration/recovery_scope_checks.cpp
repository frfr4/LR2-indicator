// Three fixed prepared-grip boundary checks for the recovery-block candidate.
#include "recovery_pressure.hpp"
#include <iostream>
#include <stdexcept>

namespace v = chart_radar::v53;
using Rows = std::vector<v::tempo_q::Sample>;
void require(bool ok, const char* why) { if (!ok) throw std::runtime_error(why); }

int main() try {
    Rows full;
    for (int i = 0; i < 16; ++i) {
        full.push_back({.1 * i, 1});
        full.push_back({.1 * i + .0005, 2});
    }
    const auto original = v::returns_o::observeAt(full, v::Motion{}, full, 300.)[3];
    auto changed = original;
    const auto whole = v::jack_recovery::scope(full, changed);
    require(whole.prepared_support > 0., "identity fixture did not prepare any grip");
    require(whole.blocks == 1 && whole.supported_blocks == 1, "identity fixture split");
    require(original == changed, "single block was not the exact Reading identity");
    require(v::jack_recovery::measure(full, 300.) == v::tempo_q::measure(v::tempo_q::source(full), 300.)[0],
            "single-block prepared fixture changed its final JACK");
    for (bool before : {true, false}) {
        Rows rows;
        const unsigned masks[] = {6, 24, 96};
        for (int i = 0; i < 24; ++i) rows.push_back({.1 * i, masks[i % 3]});
        if (before) rows.push_back({20. - .0005, 2});
        for (int i = 0; i < 4; ++i) rows.push_back({20. + .1 * i, 1});
        if (!before) rows.push_back({20.3 + .0005, 2});
        const auto base = v::returns_o::observeAt(rows, v::Motion{}, rows, 300.)[3];
        auto scoped = base;
        const auto count = v::jack_recovery::scope(rows, scoped);
        require(count.blocks == 2 && count.supported_blocks == 1, "support block mismatch");
        require(count.selected_rows == 5, "supported block lost a grace or endpoint head");
        require(count.selected_prepared_rows == 4, "supported prepared grip was lost");
        require(count.prepared_support > 0., "boundary fixture did not prepare the grace grip");
        for (size_t j = 0; j < base.size(); ++j)
            if (j < v::together::Pressure || j >= v::together::Pressure + 24)
                require(base[j] == scoped[j], "scope modified a non-pressure field");
        std::cout << "{\"check\":\"" << (before ? "grace_before_anchor" : "grace_after_anchor")
                  << "\",\"blocks\":2,\"supported_blocks\":1,\"selected_raw_rows\":5"
                  << ",\"selected_prepared_rows\":4,\"only_pressure_modified\":true,\"pass\":true}\n";
    }
    std::cout << "{\"check\":\"single_block_native_prepared_blend_identity\",\"raw_rows\":"
              << whole.observed_rows << ",\"prepared_rows\":" << whole.prepared_rows
              << ",\"bitwise_reading_identity\":true,\"final_JACK_identical\":true,\"pass\":true}\n";
    return 0;
} catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 2; }
