// Read-only diagnostics of the adopted S JACK path. No product implementation
// is overridden: all observations and final pricing call native S functions.
// With no arguments, emit synthetic boundary controls as JSONL. With chart
// paths, decode the originals at seed zero and preserve their native clock.
#include "model44.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>

namespace cr = chart_radar;
namespace v = cr::v53;
namespace n = v::open_n;
using Rows = std::vector<v::tempo_q::Sample>;
using Fields = std::map<std::string, double>;

std::string quote(const std::string& s) {
    std::ostringstream out;
    out << '"';
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') out << '\\' << c;
        else if (c < 32) out << "\\u" << std::hex << std::setw(4)
                             << std::setfill('0') << unsigned(c);
        else out << c;
    }
    out << '"';
    return out.str();
}
void fields(const Fields& values) {
    std::cout << '{';
    bool first = true;
    for (const auto& item : values) {
        if (!std::isfinite(item.second)) throw std::runtime_error("nonfinite path diagnostic");
        if (!first) std::cout << ',';
        first = false;
        std::cout << quote(item.first) << ':' << item.second;
    }
    std::cout << '}';
}
void equal(double a, double b, const char* reason) {
    if (std::abs(a - b) > 2.e-11 * std::max({1., std::abs(a), std::abs(b)}))
        throw std::runtime_error(reason);
}

// Decompose the published formula and check the reconstruction against the
// native core/effort call. These fields are explanations, never new scores.
Fields path(const v::field::Reading& x) {
    using v::together::response;
    using v::transfer::combine;
    constexpr auto a = v::independent::Rehit;
    const double raw = n::motor(a, x), mapped = n::motorMap(raw);
    const double specific = n::specific(a, x, mapped), pressure = n::pressure(x);
    const double risk = std::exp(v::transfer::headerSlope * x[v::field::Risk]);
    auto direct = x;
    direct[v::field::Gesture] = 0.;
    const double relative = std::exp(.128 * std::tanh(std::log((pressure + 1.) / (specific + 1.)) / .4));
    double y = specific * relative;
    const double afterRelative = y;
    const double pulse = 426. * response(std::sqrt(x[v::transfer::A] * x[v::transfer::B]), 7.5, 6) * response(y, 125., 6);
    y = combine(y, pulse, 14);
    const double afterPulse = y;
    const double movement = std::sqrt(x[v::together::Pressure + 15] * x[v::together::Pressure + 23]);
    const double strain = std::sqrt(x[v::together::Pressure + 10] * x[v::together::Pressure + 18]);
    const double shared = std::pow(movement / 100., .6) * std::pow(strain / 25.6, .4);
    const double gain = 1. + .18 * (response(shared, 1., 6) - .57) * (1. - response(y, 535., 10));
    y *= gain * risk;
    const double beforeArticulation = y;
    const double solo = std::hypot(x[v::articulation::Energy], 1.65 * x[v::articulation::Carry]);
    const double burst = 346. * response(x[v::articulation::Attack], 12., 7) * response(x[v::articulation::Energy], 4.7, 8) * response(y, 100., 8);
    y = combine(y, burst, 14) * (.8 + .2 * response(solo, 4.65, 9));
    const double rapid = 775. * response(x[v::articulation::Dose], 21., 10) * response(y, 450., 10);
    y = combine(y, rapid, 16) * (1. + .032 * response(x[v::articulation::Shift], 9., 6));
    const double returnEffort = std::sqrt(x[v::articulation::ReturnCarry] * x[v::articulation::ReturnEnergy]);
    const double bridge = 12.7 * returnEffort / std::hypot(1., returnEffort / 42.4) * risk;
    y = combine(y, bridge, 12);
    equal(y, n::core(a, direct, specific, pressure), "native core reconstruction differs");
    const double core = y;
    const double evidence = response(x[v::field::Gesture], 11., 8) * response(raw, 430., 6);
    const double stopAdd = evidence * (1.6 * std::max(0., std::sqrt(pressure * y) - y) + .043 * y);
    y += stopAdd;
    const double rate = v::range_m::rate(a, x);
    const double repeat = n::ref::points * std::sqrt(.5 * rate) * response(rate, 1., 2);
    const double ratio = std::sqrt(raw / n::ref::motor * pressure / n::ref::pressure);
    const double intensity = std::sqrt(raw * n::ref::points * std::pow(ratio, 1.65));
    const double effort = std::max(y, std::max(intensity, repeat) * risk);
    const double unit = x[v::field::Unit], directRate = 105. * x[v::field::Gesture + 1];
    const double native = v::returns_o::effortAt(a, x, true);
    equal(.95 * unit * effort + .05 * unit * directRate, native,
          "native effort reconstruction differs");
    Fields out{{"motor", raw}, {"mapped", mapped}, {"specific", specific},
               {"pressure", pressure}, {"relative_pressure_factor", relative},
               {"after_relative_pressure", afterRelative}, {"transfer_pulse", pulse},
               {"after_transfer_pulse", afterPulse}, {"shared_pressure_effort", shared},
               {"shared_pressure_gain", gain}, {"before_articulation", beforeArticulation},
               {"articulation_burst", burst}, {"articulation_rapid", rapid},
               {"return_bridge", bridge}, {"core", core}, {"stop_evidence", evidence},
               {"stop_additive", stopAdd}, {"fit", y}, {"rate", rate},
               {"repeat", repeat}, {"intensity", intensity}, {"risk", risk},
               {"unit", unit}, {"direct_rate", directRate}, {"native_effort", native},
               {"selected_branch", y >= std::max(intensity, repeat) * risk ? 0. : (intensity >= repeat ? 1. : 2.)},
               {"gesture_stop", x[v::field::Gesture]}, {"contact_single_rate", x[v::field::Gesture + 1]},
               {"movement", x[v::together::Movement]}, {"transfer_A", x[v::transfer::A]},
               {"transfer_B", x[v::transfer::B]}, {"return_carry", x[v::articulation::ReturnCarry]},
               {"return_energy", x[v::articulation::ReturnEnergy]}};
    for (size_t j : {size_t(0), size_t(1), size_t(2), size_t(6), size_t(80), size_t(81),
                     size_t(82), size_t(83), size_t(84), size_t(88), size_t(93),
                     size_t(105), size_t(106), size_t(107), size_t(108), size_t(109),
                     size_t(110), size_t(111), size_t(112), size_t(113), size_t(114), size_t(163)})
        out["feature_" + std::to_string(j)] = x[j];
    return out;
}

Fields topology(const Rows& rows) {
    std::array<unsigned, 7> run{}, best{};
    std::array<bool, 7> seen{};
    unsigned prev = 0;
    size_t heads = 0, returns = 0, direct = 0, lone = 0;
    for (const auto& row : rows) {
        lone += v::countKeys(row.keys) == 1;
        for (unsigned j = 0; j < 7; ++j) {
            if (row.keys & (1u << j)) {
                ++heads; returns += seen[j]; seen[j] = true;
                direct += bool(prev & (1u << j));
                ++run[j]; best[j] = std::max(best[j], run[j]);
            } else run[j] = 0;
        }
        prev = row.keys;
    }
    return {{"onset_rows", double(rows.size())}, {"key_heads", double(heads)},
            {"same_lane_returns_without_rest_filter", double(returns)},
            {"adjacent_row_lane_returns", double(direct)}, {"single_rows", double(lone)},
            {"longest_adjacent_row_lane_run", double(*std::max_element(best.begin(), best.end()))}};
}

void inspect(const std::string& name, const Rows& original, double total, double rate, double chartJack = -1.) {
    auto rows = original;
    for (auto& r : rows) r.t /= rate;
    rows = v::tempo_q::source(rows);
    const v::tempo_q::Clock clock(rows);
    const auto x = v::returns_o::observeAt(rows, v::Motion{}, rows, total);
    auto actual = path(x[3]);
    double support = 0.;
    const auto prepared = v::returns_o::prepared(rows, &support);
    Fields greatest;
    double maximum = -1., maximumU = 0.;
    size_t samples = 0;
    double final = 0.;
    if (clock.shape.size() >= 2) {
        final = v::tempo_q::integrate(clock.logRate, [&](int i) {
            const double u = v::tempo_q::origin + i * v::tempo_q::step;
            auto shape = clock.shape;
            for (auto& r : shape) r.t *= std::exp(-u);
            const auto observed = v::returns_o::observeAt(shape, v::Motion{}, shape, total);
            auto p = path(observed[3]);
            if (p["native_effort"] > maximum) {
                maximum = p["native_effort"]; maximumU = u; greatest = std::move(p);
            }
            ++samples;
            return v::tempo_q::Pair{clock.independentReturn ? v::returns_o::effortAt(3, observed[3], true) : 0., 0.};
        })[0];
    }
    const double scaled = v::balance::scaled(3, final, 0., 0.);
    if (chartJack >= 0.) equal(std::round(100. * scaled) / 100., chartJack, "native full-chart JACK differs");
    std::cout << "{\"case\":" << quote(name) << ",\"rate\":" << rate << ",\"total\":" << total
              << ",\"topology\":";
    fields(topology(rows));
    std::cout << ",\"clock\":";
    fields({{"log_rate", clock.logRate}, {"independent_return", double(clock.independentReturn)},
            {"prepared_rows", double(prepared.size())}, {"prepared_support", support},
            {"sample_count", double(samples)}, {"max_sample_u", maximumU}});
    std::cout << ",\"at_actual_clock\":"; fields(actual);
    std::cout << ",\"largest_ungated_sample\":"; fields(greatest);
    std::cout << ",\"jack_source_unrounded\":" << final << ",\"jack_before_display_round\":" << scaled
              << ",\"jack_display\":" << std::round(100. * scaled) / 100.
              << ",\"model_fits\":0}\n";
}

Rows repeating(std::initializer_list<unsigned> masks, size_t count, double gap = .1) {
    std::vector<unsigned> cycle(masks);
    Rows rows;
    for (size_t i = 0; i < count; ++i) rows.push_back({gap * i, cycle[i % cycle.size()]});
    return rows;
}
void append(Rows& out, const Rows& next, double rest = 16.) {
    const double start = out.empty() ? 0. : out.back().t + rest;
    for (auto r : next) { r.t += start; out.push_back(r); }
}

// Controlled intervention for attribution only: keep every full-chart JACK
// reading fixed, replace solely its 24 global pressure coordinates with the
// unchanged prefix's coordinates, and call the native pricing function.
void pressureIntervention(const Rows& prefix, const Rows& full, double rate) {
    auto p = prefix, f = full;
    for (auto& r : p) r.t /= rate;
    for (auto& r : f) r.t /= rate;
    p = v::tempo_q::source(p); f = v::tempo_q::source(f);
    const auto xp = v::returns_o::observeAt(p, v::Motion{}, p, 300.)[3];
    const auto xf = v::returns_o::observeAt(f, v::Motion{}, f, 300.)[3];
    auto stripped = xf;
    std::copy_n(xp.begin() + v::together::Pressure, 24,
                stripped.begin() + v::together::Pressure);
    const v::tempo_q::Clock clock(f);
    double integrated = v::tempo_q::integrate(clock.logRate, [&](int i) {
        auto rows = clock.shape;
        const double stretch = std::exp(-(v::tempo_q::origin + i * v::tempo_q::step));
        for (auto& r : rows) r.t *= stretch;
        Rows before(rows.begin(), rows.begin() + prefix.size());
        auto x = v::returns_o::observeAt(rows, v::Motion{}, rows, 300.)[3];
        const auto prior = v::returns_o::observeAt(before, v::Motion{}, before, 300.)[3];
        std::copy_n(prior.begin() + v::together::Pressure, 24,
                    x.begin() + v::together::Pressure);
        return v::tempo_q::Pair{v::returns_o::effortAt(3, x, true), 0.};
    })[0];
    std::cout << "{\"diagnostic\":\"replace_only_global_pressure_with_prefix\",\"rate\":" << rate
              << ",\"native_prefix_effort\":" << v::returns_o::effortAt(3, xp, true)
              << ",\"native_full_effort\":" << v::returns_o::effortAt(3, xf, true)
              << ",\"intervened_full_effort\":" << v::returns_o::effortAt(3, stripped, true)
              << ",\"intervened_full_jack_before_round\":" << v::balance::scaled(3, integrated, 0., 0.)
              << ",\"product_or_candidate_change\":false}\n";
}

int main(int argc, char** argv) try {
    std::cout << std::setprecision(17);
    if (argc > 1) {
        for (int i = 1; i < argc; ++i) {
            const std::filesystem::path file(argv[i]);
            cr::RadarTempo tempo;
            const auto chart = cr::decodeChart(file, 7, 0, &tempo);
            const auto measured = cr::v44::measure(chart, tempo);
            const auto keys = v::tempo_q::source(v::independent::keyboard(chart, tempo));
            inspect(file.stem().string(), keys, chart.total, 1., cr::v44::scores(measured)[cr::detailOrder[3]]);
        }
        return !std::cout.good();
    }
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
    auto prefix = repeating({1}, 4);
    auto singles = prefix;
    append(singles, repeating({2, 4, 8, 16, 32, 64}, 96, .05));
    cases.emplace_back("four_jack_then_rest_fast_single_roll", singles);
    auto chords = prefix;
    append(chords, repeating({6, 24, 96}, 96, .05));
    cases.emplace_back("four_jack_then_rest_fast_disjoint_chords", chords);
    for (const auto& item : cases)
        for (double rate : {.5, 1., 1.5}) inspect(item.first, item.second, 300., rate);
    for (double rate : {.5, 1., 1.5}) pressureIntervention(prefix, chords, rate);
    // An explicit lane group counts n physical strikes but n-1 returns.
    for (unsigned count : {1u, 2u, 3u, 4u, 8u}) {
        v::fingers::Groups lane;
        for (unsigned i = 0; i < count; ++i) lane.strike(.1 * i, i > 0, .1);
        std::cout << "{\"boundary\":\"group_head_vs_return\",\"strikes\":" << count
                  << ",\"native_group_length\":" << lane.length << ",\"actual_reinputs\":" << count - 1
                  << ",\"native_log1p_length\":" << std::log1p(lane.length)
                  << ",\"log1p_reinputs\":" << std::log1p(count - 1) << "}\n";
    }
    return !std::cout.good();
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n'; return 2;
}
