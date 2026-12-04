// Export numeric note intervals; asset names and content are never read here.
#include "events.hpp"
#include <iomanip>
#include <iostream>

using namespace chart_radar;
namespace es = chart_radar::event_sidecar;

template<class Rows, class Write>
void array(const Rows& rows, Write write) {
    bool first = true;
    std::cout << '[';
    for (const auto& row : rows) {
        if (!first) std::cout << ',';
        write(row);
        first = false;
    }
    std::cout << ']';
}

int main(int argc,char** argv) try {
    if (argc != 2) return 1;
    const std::filesystem::path path(argv[1]);
    const auto md5 = path.stem().string();
    const auto seed = es::catalogSeed(md5);
    const auto data = es::read(path,seed);
    const auto& chart = data.chart;
    double mainBpm = 0.;
    const auto full = v37::timeline(chart,data.tempo,mainBpm);
    const auto keys = v53::independent::keyboard(chart,data.tempo);
    std::cout << std::setprecision(17) << "{\"version\":1,\"md5\":\"" << md5
              << "\",\"seed\":" << seed << ",\"mode\":7,\"total\":" << chart.total
              << ",\"rank\":" << chart.judgeRank << ",\"gauge_heads\":" << gaugeNoteCount(chart);
    std::cout << ",\"notes\":";
    size_t i = 0;
    array(chart.notes,[&](const Note& n) {
        std::cout << '[' << n.lane << ',' << n.start << ',' << n.end << ',' << n.beat << ','
                  << int(data.judged[i++]) << ']';
    });
    std::cout << ",\"edges\":";
    array(data.edges,[](const es::Edge& e) {
        std::cout << '[' << e.t << ',' << e.heads << ',' << e.starts << ',' << e.releases
                  << ',' << e.heldBefore << ',' << e.heldAfter << ']';
    });
    auto pair = [](const auto& item) {
        std::cout << '[' << item.first << ',' << item.second << ']';
    };
    std::cout << ",\"bpm_time\":"; array(data.tempo.tempos,pair);
    std::cout << ",\"bpm_beat\":"; array(data.tempo.beatTempos,pair);
    std::cout << ",\"changes\":";
    array(chart.changes,[](const Change& item) {
        std::cout << '[' << item.time << ',' << item.ratio << ',' << item.stop
                  << ',' << int(item.reversal) << ']';
    });
    // As in v53/articulation/extract.cpp, preserve the separate keyboard and
    // full-frame time origins. A leading scratch can change rounding by 1us.
    auto us = [](double time) { return static_cast<int64_t>(std::nearbyint(time*1.e6)); };
    std::cout << ",\"legacy\":[";
    array(keys,[&](const auto& row) {
        std::cout << '[' << us(row.t) << ',' << (unsigned(row.keys)&127u) << ']';
    });
    std::cout << ',';
    array(full,[&](const auto& row) {
        std::cout << '[' << us(row.t) << ',' << (unsigned(row.keys)&127u)
                  << ',' << int(bool(row.scratch)) << ']';
    });
    std::cout << "]}\n";
    return std::cout.good() ? 0 : 2;
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 3;
}
