// Read catalog + export53 measurements joined on MD5 by the caller.
#include "pattern53.hpp"
#include <iostream>
#include <iomanip>
#include <string>
using namespace chart_radar::v53::study;

int main() {
    std::cout << std::fixed << std::setprecision(2);
    for (std::string key; std::cin >> key;) {
        Axes original{};
        std::array<double,365> m{};
        for (auto& x : original) if (!(std::cin >> x)) return 1;
        for (auto& x : m) if (!(std::cin >> x)) return 1;
        // v53/export53.cpp writes 8 ablated scores, 8 raw scores, 5 values,
        // 12 x 6 motion summaries, 12 starts, residual, 10 mini stats, coupled.
        const auto rate = [&](int channel) {
            const int at = 21 + 6*channel;
            return sustainedRate(m[at+1], m[at+3], m[at+2]);
        };
        const Evidence e{rate(0), rate(4), rate(3), rate(6), rate(7), rate(9), rate(11),
            .50*m[107]+.35*m[110]+.15*m[108], m[116], m[105], m[10], m[16], m[17], m[20]};
        std::cout << key;
        for (double s : attribute(original,e)) std::cout << '\t' << s;
        std::cout << '\n';
    }
    return std::cin.eof() && std::cout.good() ? 0 : 2;
}
