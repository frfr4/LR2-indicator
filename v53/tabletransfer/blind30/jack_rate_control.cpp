// 실제 키 간격과 TOTAL을 고정해 S가 같은 레인의 속도와 반복 길이에 얼마나 반응하는지 본다.
#include "model44.hpp"
#include <array>
#include <iomanip>
#include <iostream>

namespace tempo = chart_radar::v53::tempo_q;
namespace balance = chart_radar::v53::balance;

int main() {
    const std::array<std::pair<const char*, unsigned>, 2> grips{{
        {"one_key", 1u}, {"four_keys", 0b1010101u}
    }};
    std::cout << std::setprecision(17)
              << "grip\trows\trate\tgap_ms\thits_per_second_per_lane\tjack\tchord\n";
    for (const auto& [name, keys] : grips) {
        for (int length : {4, 12, 32}) {
            double previous = -1.;
            for (double rate : {.75, .9, 1., 1.15, 1.3, 1.5, 2.}) {
                const double gap = .125 / rate;
                std::vector<tempo::Sample> rows;
                for (int i = 0; i < length; ++i) rows.push_back({i * gap, keys});
                const auto costs = tempo::measure(rows, 300.);
                const double jack = balance::scaled(3, costs[0], 0., 0.);
                const double chord = balance::scaled(4, costs[1], 0., 0.);
                if (!std::isfinite(jack) || !std::isfinite(chord) || jack < previous)
                    return 1;
                previous = jack;
                std::cout << name << '\t' << length << '\t' << rate << '\t' << gap * 1000.
                          << '\t' << 1. / gap << '\t' << jack << '\t' << chord << '\n';
            }
        }
    }
    return std::cout.good() ? 0 : 2;
}
