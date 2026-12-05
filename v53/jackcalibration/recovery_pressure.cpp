// Separate recovery-block candidate audit; reuse the frozen baseline fixtures.
#define main native_path_baseline_main
#include "native_path.cpp"
#undef main
#include "recovery_pressure.hpp"

void compareRecovery(const std::string& name, const Rows& original, double total, double rate) {
    auto rows = original;
    for (auto& row : rows) row.t /= rate;
    rows = v::tempo_q::source(rows);
    const auto base = v::returns_o::observeAt(rows, v::Motion{}, rows, total)[3];
    auto changed = base;
    const auto scope = v::jack_recovery::scope(rows, changed);
    if (scope.blocks <= 1 && base != changed) throw std::runtime_error("single-block Reading changed");
    const double before = v::tempo_q::measure(rows, total)[0];
    const double after = v::jack_recovery::measure(rows, total);
    std::cout << "{\"case\":" << quote(name) << ",\"rate\":" << rate
              << ",\"total\":" << total << ",\"baseline_source\":" << before
              << ",\"candidate_source\":" << after
              << ",\"baseline_jack\":" << v::balance::scaled(3, before, 0., 0.)
              << ",\"candidate_jack\":" << v::balance::scaled(3, after, 0., 0.)
              << ",\"scope\":";
    fields({{"blocks", double(scope.blocks)},
            {"supported_blocks", double(scope.supported_blocks)},
            {"pressure_changed", double(scope.pressure_changed)},
            {"observed_rows", double(scope.observed_rows)}, {"selected_rows", double(scope.selected_rows)},
            {"prepared_rows", double(scope.prepared_rows)}, {"selected_prepared_rows", double(scope.selected_prepared_rows)},
            {"prepared_support", scope.prepared_support}});
    std::cout << ",\"baseline_actual\":"; fields(path(base));
    std::cout << ",\"candidate_actual\":"; fields(path(changed));
    std::cout << ",\"fits\":0}\n";
}

// These are exactly the 31 predeclared baseline constructions in native_path.
// Keeping their names/rates lets the runner compare against the saved 93 rows,
// including bitwise baseline output equality before examining the candidate.
std::vector<std::pair<std::string, Rows>> recoveryCases() {
    std::vector<std::pair<std::string, Rows>> cases;
    for (unsigned count : {1u, 2u, 3u, 4u, 8u, 16u, 64u})
        cases.emplace_back("same_lane_" + std::to_string(count), repeating({1}, count));
    cases.emplace_back("fresh_seven_lanes", repeating({1, 2, 4, 8, 16, 32, 64}, 7));
    cases.emplace_back("two_hit_handoffs", repeating({1, 1, 2, 2, 4, 4, 8, 8}, 64));
    cases.emplace_back("three_hit_handoffs", repeating({1, 1, 1, 2, 2, 2, 4, 4, 4}, 63));
    cases.emplace_back("four_hit_handoffs", repeating({1, 1, 1, 1, 2, 2, 2, 2}, 64));
    cases.emplace_back("alternating_single_lanes", repeating({1, 64}, 64));
    cases.emplace_back("same_lane_64_with_opposite_hand_fillers", repeating({1, 64}, 128, .05));
    cases.emplace_back("seven_lane_roll", repeating({1, 2, 4, 8, 16, 32, 64}, 70, .05));
    cases.emplace_back("fixed_pair", repeating({3}, 64));
    auto cycle = repeating({3, 12, 48}, 96);
    cases.emplace_back("disjoint_pair_cycle", cycle);
    append(cycle, repeating({64}, 1));
    cases.emplace_back("disjoint_pair_cycle_then_rest_single", cycle);
    auto pairEnd = repeating({3, 12, 48}, 96);
    append(pairEnd, repeating({3}, 1));
    cases.emplace_back("disjoint_pair_cycle_then_rest_pair", pairEnd);
    for (auto named : std::vector<std::pair<std::string, Rows>>{
             {"disjoint_two_cycle", repeating({3, 12}, 96)},
             {"changing_disjoint_pair_cycle", repeating({3, 12, 48, 65, 6, 24}, 96)}}) {
        cases.push_back(named);
        append(named.second, repeating({64}, 1));
        named.first += "_then_rest_single";
        cases.push_back(named);
    }
    for (double rest : {.1, .32, .5, 1., 2., 8., 16.})
        cases.emplace_back("two_hits_gap_" + std::to_string(rest), Rows{{0., 1}, {rest, 1}});
    auto prefix = repeating({1}, 4), singles = prefix, chords = prefix;
    append(singles, repeating({2, 4, 8, 16, 32, 64}, 96, .05));
    cases.emplace_back("four_jack_then_rest_fast_single_roll", singles);
    append(chords, repeating({6, 24, 96}, 96, .05));
    cases.emplace_back("four_jack_then_rest_fast_disjoint_chords", chords);
    return cases;
}

int main(int argc, char** argv) try {
    std::cout << std::setprecision(17);
    if (argc == 2 && std::string(argv[1]) == "--slow-coverage") {
        // A different coverage boundary from two fast alternating axes:
        // 500 ms same-lane returns, with or without 50 ms pair accompaniment.
        for (unsigned count : {16u, 64u}) {
            const auto solo = repeating({1}, count, .5);
            Rows accompanied;
            const unsigned chord[] = {6, 24, 96};
            for (unsigned i = 0; i < count; ++i) {
                accompanied.push_back({.5 * i, 1});
                if (i + 1 < count)
                    for (unsigned j = 1; j < 10; ++j)
                        accompanied.push_back({.5 * i + .05 * j, chord[(j - 1) % 3]});
            }
            for (double rate : {.5, 1., 1.5}) {
                compareRecovery("slow_axis_" + std::to_string(count), solo, 300., rate);
                compareRecovery("slow_axis_" + std::to_string(count) + "_with_pair_accompaniment",
                                accompanied, 300., rate);
            }
        }
        return !std::cout.good();
    }
    if (argc > 1) {
        for (int i = 1; i < argc; ++i) {
            const std::filesystem::path file(argv[i]);
            cr::RadarTempo tempo;
            const auto chart = cr::decodeChart(file, 7, 0, &tempo);
            const auto measured = cr::v44::measure(chart, tempo);
            const auto rows = v::independent::keyboard(chart, tempo);
            auto changed = measured;
            changed.actions[3][v::field::Gesture + 2] = v::jack_recovery::measure(rows, chart.total);
            const auto a = cr::v44::scores(measured), b = cr::v44::scores(changed);
            const auto ga = cr::v44::chartLamps(measured, chart.judgeRank);
            const auto gb = cr::v44::chartLamps(changed, chart.judgeRank);
            for (size_t j = 0; j < 8; ++j) if (j != 3)
                equal(a[cr::detailOrder[j]], b[cr::detailOrder[j]], "unrelated axis changed");
            equal(ga.easy, gb.easy, "EASY changed"); equal(ga.hard, gb.hard, "HARD changed");
            compareRecovery(file.stem().string(), v::tempo_q::source(rows), chart.total, 1.);
        }
    } else {
        for (const auto& item : recoveryCases())
            for (double rate : {.5, 1., 1.5}) compareRecovery(item.first, item.second, 300., rate);
    }
    return !std::cout.good();
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n'; return 2;
}
