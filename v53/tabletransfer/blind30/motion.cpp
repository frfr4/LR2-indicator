#include "../../identifiability/events/events.hpp"
#include <iomanip>
#include <iostream>

namespace cr = chart_radar;
namespace ev = cr::event_sidecar;
namespace fg = cr::v53::fingering;

int main(int argc, char** argv) try {
    if (argc != 2) throw std::runtime_error("MD5.bms 경로가 필요합니다");
    const std::filesystem::path path(argv[1]);
    const auto md5 = path.stem().string();
    const auto timeline = ev::read(path, ev::catalogSeed(md5));
    std::cout << std::setprecision(17) << "chart\t" << md5 << '\t' << timeline.chart.total << '\n';
    for (auto& edge : timeline.edges) {
        std::cout << "edge\t" << edge.t << '\t' << edge.heads << '\t' << edge.starts
                  << '\t' << edge.releases << '\t' << edge.heldBefore << '\n';
    }
    for (std::string order : fg::orders) {
        auto placed = timeline.chart;
        for (auto& note : placed.notes) {
            if (note.lane < 7) note.lane = int(order.find(char('1' + note.lane)));
        }
        std::stable_sort(placed.notes.begin(), placed.notes.end(), [](const auto& a, const auto& b) {
            return std::pair{a.start, a.lane} < std::pair{b.start, b.lane};
        });
        const auto m = cr::v44::measure(placed, timeline.tempo);
        const auto scores = cr::v44::scores(m);
        std::cout << "axis\t" << order;
        for (auto j : cr::detailOrder) std::cout << '\t' << scores[j];
        std::cout << '\n';
        for (int device = 0; device < 2; ++device) {
            const fg::Map map(order.c_str(), device);
            std::cout << "hand\t" << order << '\t' << (device ? "controller" : "keyboard");
            for (unsigned i = 0; i < 7; ++i)
                std::cout << '\t' << (map.hand[1u<<i][0] | (map.hand[1u<<i][1]<<4));
            // 배치 변경을 이미 채보에 적용했으므로 선곡 측정의 원배치/해당 장비 프로필이다.
            for (auto v : m.hands[device][fg::Fourth]) std::cout << '\t' << v;
            std::cout << '\n';
        }
    }
    return std::cout.good() ? 0 : 2;
} catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
