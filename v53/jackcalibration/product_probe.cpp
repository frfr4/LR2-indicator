// Verify the installed source path, without including either research wrapper.
#include "model44.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>

namespace cr = chart_radar;
namespace v = cr::v53;

int main(int argc, char** argv) try {
    std::cout << std::setprecision(17);
    for (int i = 1; i < argc; ++i) {
        const std::filesystem::path path(argv[i]);
        const auto id = path.stem().string();
        if (id.size() != 32 || id.find_first_not_of("0123456789abcdef") != std::string::npos)
            throw std::invalid_argument("Expected an exact-MD5 input filename");
        cr::RadarTempo timing;
        const auto chart = cr::decodeChart(path, 7, 0, &timing);
        const auto m = cr::v44::measure(chart, timing);
        const auto scores = cr::v44::scores(m);
        const auto gauge = v::player_s::estimate(m, chart.judgeRank, v::conversion::neutralActions(m));
        const auto lamps = cr::v44::chartLamps(m, chart.judgeRank);
        std::cout << "{\"md5\":\"" << id << "\",\"scores\":[";
        for (size_t j = 0; j < cr::Count; ++j) {
            if (j) std::cout << ',';
            std::cout << scores[cr::detailOrder[j]];
        }
        std::cout << "],\"jack_unrounded\":" << v::balance::scaled(3, m.actions[3][v::field::Gesture + 2], 0., 0.)
                  << ",\"gauge_unrounded\":[" << gauge[0] << ',' << gauge[1]
                  << "],\"lamps\":[" << lamps.easy << ',' << lamps.hard << "]}\n";
    }
    return !std::cout.good();
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
