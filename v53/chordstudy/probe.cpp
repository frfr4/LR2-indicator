#include "model44.hpp"
#include "regrip.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <string>
#include <sstream>
#include <vector>

namespace c = chart_radar::v53::chordstudy;
namespace f = chart_radar::v53::fingering;

int main(int argc, char** argv) try {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    std::cout << std::setprecision(17);
    if (argc == 4 && std::string(argv[1]) == "--price") {
        const c::Work prices{std::stod(argv[2]), std::stod(argv[3])};
        for (double chord, bilateral, hand; std::cin >> chord >> bilateral >> hand;)
            std::cout << c::points(chord, {bilateral, hand}, prices) << '\n';
    } else if (argc == 2 && std::string(argv[1]) == "--scale") {
        for (double jack, chord; std::cin >> jack >> chord;) {
            std::cout << chart_radar::v53::balance::scaled(3, jack, 0., 0.) << '\t'
                      << chart_radar::v53::balance::scaled(4, chord, 0., 0.) << '\n';
        }
    } else if (argc > 3 && std::string(argv[1]) == "--charts") {
        using namespace chart_radar;
        std::istringstream inputOrders(argv[2]);
        std::vector<std::string> orders;
        std::vector<c::Geometry> maps;
        for (std::string order; inputOrders >> order;) {
            auto sorted = order;
            std::sort(sorted.begin(), sorted.end());
            if (sorted != "1234567") return 6;
            for (bool pad : {false, true}) {
                const f::Map direct(order.c_str(), pad);
                std::string reverse(order.rbegin(), order.rend());
                const f::Map exchange(reverse.c_str(), pad, true);
                for (unsigned mask = 0; mask < 128; ++mask)
                    for (unsigned hand = 0; hand < 2; ++hand)
                        if (direct.hand[mask][hand] != exchange.hand[mask][hand]) return 7;
                maps.emplace_back(direct);
            }
            orders.push_back(order);
        }
        if (orders.empty()) return 6;
        for (int i = 3; i < argc; ++i) {
            const std::filesystem::path path(argv[i]);
            RadarTempo tempo;
            auto chart = decodeChart(path, 7, 0, &tempo);
            const auto keyboard = v53::independent::keyboard(chart, tempo);
            auto keys = v53::tempo_q::source(keyboard);
            std::vector<c::Event> onsets;
            for (const auto& row : keys) onsets.push_back({row.t, row.keys});
            for (size_t index = 0; index < orders.size(); ++index) {
                const auto& positions = orders[index];
                auto moved = keys;
                for (auto& row : moved) {
                    unsigned bits = 0;
                    for (unsigned k = 0; k < 7; ++k)
                        if (row.keys & (1u << k)) bits |= 1u << positions.find(char('1' + k));
                    row.keys = bits;
                }
                auto old = v53::tempo_q::measure(moved, chart.total);
                std::cout << path.stem().string() << '\t' << positions;
                for (size_t j = 0; j < 2; ++j)
                    std::cout << '\t' << v53::balance::scaled(3 + j, old[j], 0., 0.);
                for (bool pad : {false, true}) {
                    for (double x : c::measure(onsets, maps[2*index + pad], 1.)) std::cout << '\t' << x;
                }
                std::cout << '\n';
            }
        }
        return std::cout.good() ? 0 : 4;
    } else if (argc == 2 && std::string(argv[1]) == "--clocks") {
        std::vector<c::Geometry> maps;
        for (const char* order : f::orders) {
            for (bool pad : {false, true}) maps.emplace_back(f::Map(order, pad));
        }
        for (std::string id; std::cin >> id;) {
            double unused;
            for (unsigned j = 0; j < 73; ++j) if (!(std::cin >> unused)) return 2;
            size_t n;
            if (!(std::cin >> n)) return 2;
            std::vector<c::Event> rows(n);
            for (auto& row : rows) {
                long long us;
                if (!(std::cin >> us >> row.keys)) return 3;
                row.t = us * 1.e-6;
            }
            if (!(std::cin >> n)) return 3;
            for (size_t j = 0; j < 3 * n; ++j) if (!(std::cin >> unused)) return 3;
            std::cout << id;
            for (double speed : {.98, 1., 1.02}) {
                for (const auto& g : maps) {
                    for (double value : c::measure(rows, g, speed))
                        std::cout << '\t' << value;
                }
            }
            std::cout << '\n';
        }
    } else return 1;
    return std::cin.eof() && std::cout.good() ? 0 : 4;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 5;
}
