// Exercise only installed runtime headers. This probe never includes a research
// score wrapper; the same translation unit is compiled against S and v54.
#include "model44.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <stdexcept>

namespace cr = chart_radar;
namespace v = cr::v53;

template<class T> void array(const T& values) {
    std::cout << '[';
    bool comma = false;
    for (const auto& value : values) {
        if (comma) std::cout << ',';
        comma = true;
        std::cout << value;
    }
    std::cout << ']';
}

struct Gauge {
    v::conversion::Actions actions{};
    v::conversion::Input basis{};
    v::player_s::Coordinates easy{}, hard{};
    std::array<double, 2> value{};
};

Gauge gauge(const cr::v44::Sections& m, int rank) {
    Gauge g;
    g.actions = v::conversion::neutralActions(m);
    v::conversion::estimate(m, rank, g.actions, &g.basis);
    if (g.basis.valid) {
        g.easy = v::player_s::encode(m, g.basis.easy, false);
        g.hard = v::player_s::encode(m, g.basis.hard, true);
    }
    g.value = v::player_s::estimate(m, rank, g.actions);
    return g;
}

bool same(const Gauge& a, const Gauge& b) {
    return a.actions == b.actions && a.basis.valid == b.basis.valid &&
           a.basis.easy == b.basis.easy && a.basis.hard == b.basis.hard &&
           a.basis.ec == b.basis.ec && a.basis.hc == b.basis.hc &&
           a.easy == b.easy && a.hard == b.hard && a.value == b.value;
}

int main(int argc, char** argv) try {
    if (argc < 2) throw std::invalid_argument("product_probe EXACT_MD5_CHART [...]");
    std::cout << std::setprecision(17);
    for (int i = 1; i < argc; ++i) {
        const std::filesystem::path path(argv[i]);
        const auto id = path.stem().string();
        if (id.size() != 32 || id.find_first_not_of("0123456789abcdef") != std::string::npos)
            throw std::invalid_argument("Expected an exact-MD5 input filename");
        const unsigned seed = static_cast<unsigned>(std::stoul(id.substr(0, 8), nullptr, 16));
        cr::RadarTempo timing;
        const auto chart = cr::decodeChart(path, 7, seed, &timing);
        const auto measured = cr::v44::measure(chart, timing);
        const auto before = gauge(measured, chart.judgeRank);
        const auto scores = cr::v44::scores(measured);
        const auto lamps = cr::v44::chartLamps(measured, chart.judgeRank);
        const auto after = gauge(measured, chart.judgeRank);
        const auto repeated = cr::v44::measure(chart, timing);
        const auto repeatedScores = cr::v44::scores(repeated);
        if (!same(before, after) || scores != cr::v44::scores(measured))
            throw std::runtime_error("Scoring changes its source observations");
        if (!same(before, gauge(repeated, chart.judgeRank)) || scores != repeatedScores ||
            measured.gaugePath != repeated.gaugePath || measured.gaugeFlags != repeated.gaugeFlags)
            throw std::runtime_error("Repeated chart measurement retains mutable state");
        std::cout << "{\"md5\":\"" << id << "\",\"seed\":" << seed << ",\"scores\":[";
        for (size_t j = 0; j < cr::Count; ++j) {
            if (j) std::cout << ',';
            std::cout << scores[cr::detailOrder[j]];
        }
        std::cout << "],\"jack_unrounded\":"
                  << v::balance::scaled(3, measured.actions[3][v::field::Gesture + 2], 0., 0.)
                  << ",\"gauge_valid\":" << (before.basis.valid ? "true" : "false")
                  << ",\"gauge_flags\":" << measured.gaugeFlags << ",\"gauge_actions\":";
        array(before.actions);
        std::cout << ",\"gauge_basis_easy\":"; array(before.basis.easy);
        std::cout << ",\"gauge_basis_hard\":"; array(before.basis.hard);
        std::cout << ",\"gauge_cost_easy\":"; array(before.basis.ec);
        std::cout << ",\"gauge_cost_hard\":"; array(before.basis.hc);
        std::cout << ",\"gauge_encoded_easy\":"; array(before.easy);
        std::cout << ",\"gauge_encoded_hard\":"; array(before.hard);
        std::cout << ",\"gauge_path\":"; array(measured.gaugePath);
        std::cout << ",\"gauge_unrounded\":"; array(before.value);
        std::cout << ",\"lamps\":[" << lamps.easy << ',' << lamps.hard << ']'
                  << ",\"repeat_measurement_exact\":true,\"score_readonly\":true}\n";
    }
    return !std::cout.good();
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
