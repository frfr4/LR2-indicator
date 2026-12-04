#include "MinaCalc.h"

#include <cmath>
#include <iomanip>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

#ifndef EXPECT_MINA_VERSION
#define EXPECT_MINA_VERSION 527
#endif

// 디스크의 각 행은 첫 판정 가능 행에 대한 상대 시각(초)과 4키 마스크다.
int main(int argc, char** argv) {
    try {
        const std::string mode = argc == 2 ? argv[1] : "--official-1x";
        if (argc > 2 || (mode != "--official-1x" && mode != "--direct" && mode != "--all-rate-verify")) {
            throw std::invalid_argument("usage: mina4 [--official-1x|--direct|--all-rate-verify]");
        }
        std::vector<NoteInfo> rows;
        float seconds;
        while (std::cin >> seconds) {
            unsigned mask;
            if (!(std::cin >> mask) || !std::isfinite(seconds) || mask < 1 || mask > 15 ||
                (!rows.empty() && seconds <= rows.back().rowTime)) {
                throw std::invalid_argument("invalid four-key input");
            }
            rows.push_back({mask, seconds});
        }
        if (!std::cin.eof() || rows.size() < 2 || GetCalcVersion() != EXPECT_MINA_VERSION) {
            throw std::invalid_argument("invalid chart or calculator version");
        }
        auto calc = std::make_unique<Calc>();
        std::vector<float> output;
        if (mode == "--direct") {
            calc->ssr = false;
            calc->debugmode = false;
            calc->keycount = 4;
            output = calc->CalcMain(rows, 1.F, .93F);
        } else {
            // Etterna의 선곡 차트 MSD. 네 번째 원소가 1.0x다.
            output = MinaSDCalc(rows, 4, calc.get()).at(3);
            if (mode == "--all-rate-verify") {
                auto single = std::make_unique<Calc>();
                single->ssr = false;
                single->debugmode = false;
                single->keycount = 4;
                if (single->CalcMain(rows, 1.F, .93F) != output) {
                    throw std::runtime_error("full 0.7x..2.0x official reader disagrees");
                }
            }
        }
        if (output.size() != 8) {
            throw std::runtime_error("eight MSD values required");
        }
        std::cout << std::setprecision(9);
        for (size_t i = 0; i < output.size(); ++i) {
            if (!std::isfinite(output[i])) throw std::runtime_error("non-finite MSD");
            std::cout << (i ? "\t" : "") << output[i];
        }
        std::cout << '\n';
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
