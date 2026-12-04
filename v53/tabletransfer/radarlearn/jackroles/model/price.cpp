#include <array>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>

// 인자와 표준 입력은 TECH, CHORD, JACK 순서다.
// 입력 한 줄: MD5, 원래 세 S 원시값, short_handoff, chord_core, long_anchor.
int main(int argc, char** argv) {
    if (argc != 4) return 1;
    std::array<double, 3> beta{};
    for (int i = 0; i < 3; ++i) {
        beta[i] = std::stod(argv[i + 1]);
        if (!std::isfinite(beta[i]) || beta[i] < 0) return 1;
    }
    std::cout << std::setprecision(17);
    std::string md5;
    while (std::cin >> md5) {
        std::array<double, 3> base{}, motion{};
        for (double& v : base) if (!(std::cin >> v) || !std::isfinite(v)) return 2;
        for (double& v : motion) if (!(std::cin >> v) || !std::isfinite(v) || v < 0) return 2;
        std::cout << md5;
        for (int j = 0; j < 3; ++j) std::cout << '\t' << base[j] + beta[j] * motion[j];
        std::cout << '\n';
    }
    return std::cin.eof() ? 0 : 2;
}
