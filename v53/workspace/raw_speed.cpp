// v53S 합성 채보의 순수 가속 검사. 저장소 루트에서 실행한다.
// c++ -std=c++17 -O2 -I"$OPENLR2/LR2/chart_radar" v53/workspace/raw_speed.cpp -o "$PRIVATE/raw_speed"
// python v53/fingering/layout_controls.py --raw-speed "$PRIVATE/raw_speed"
#include "model44.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>

using namespace chart_radar;

int main(int argc, char** argv) try {
    // layout_controls.py가 기존 일곱 BPM과 BPM 150의 원본 13개를 전달한다.
    std::vector<int> speeds;
    int arg = 1;
    while (arg < argc && std::string(argv[arg]) != "--")
        speeds.push_back(std::stoi(argv[arg++]));
    ++arg;
    if (speeds.size() != 7 || argc - arg != 13 || speeds.front() <= 0 ||
        std::find(speeds.begin(), speeds.end(), 150) == speeds.end())
        throw std::runtime_error("일곱 BPM, 구분자 --, BPM 150의 합성 BMS 13개가 필요합니다");
    for (size_t i = 1; i < speeds.size(); ++i)
        if (speeds[i] <= speeds[i-1]) throw std::runtime_error("BPM은 증가해야 합니다");

    const char* axes[] = {"JACK", "CHORD"};
    std::array<int,2> equal{}, lower{};
    int comparisons = 0;
    std::cerr << std::setprecision(17);
    for (; arg < argc; ++arg) {
        const std::filesystem::path path = argv[arg];
        RadarTempo tempo;
        const auto chart = decodeChart(path, 7, 0, &tempo);
        for (std::string order : v53::fingering::orders) {
            auto moved = chart;
            for (auto& note : moved.notes)
                if (note.lane >= 0 && note.lane < 7)
                    note.lane = int(order.find(char('1'+note.lane)));
            std::stable_sort(moved.notes.begin(), moved.notes.end(), [](const Note& a, const Note& b) {
                return std::pair{a.start,a.lane} < std::pair{b.start,b.lane};
            });
            const auto sections = v44::measure(moved, tempo);
            const auto scores = v44::scores(sections);
            const auto keys = v53::tempo_q::source(v53::independent::keyboard(moved, tempo));
            std::array<double,2> previous{};
            int previousBpm = 0;
            for (int bpm : speeds) {
                // 레인을 재배치한 원본의 마이크로초 시각을 한 번만 고정한다.
                auto timed = keys;
                for (auto& row : timed) row.t /= bpm / 150.;
                const auto cost = v53::tempo_q::measure(timed, moved.total);
                for (size_t axis = 0; axis < cost.size(); ++axis) {
                    const size_t j = 3 + axis;
                    const auto& load = sections.actionLoad;
                    // S의 scaled()에서 두 축은 cost만 사용한다.
                    const double raw = v53::balance::scaled(j, cost[axis], load.peak[j], load.work[j]);
                    if (!std::isfinite(raw)) throw std::runtime_error("유한하지 않은 축 점수");
                    if (bpm == 150 &&
                        (cost[axis] != sections.actions[j][v53::field::Gesture+2] ||
                         std::round(100.*raw)/100. != scores[detailOrder[j]]))
                        throw std::runtime_error("기준 BPM에서 게임 계산과 불일치");
                    if (previousBpm) {
                        equal[axis] += raw == previous[axis];
                        if (raw < previous[axis]) {
                            ++lower[axis];
                            std::cerr << path.stem().string() << ' ' << order << ' ' << axes[axis]
                                      << ' ' << previousBpm << "→" << bpm << ' ' << previous[axis]
                                      << "→" << raw << '\n';
                        }
                    }
                    previous[axis] = raw;
                }
                comparisons += previousBpm != 0;
                previousBpm = bpm;
            }
        }
    }
    for (size_t axis = 0; axis < equal.size(); ++axis)
        std::cout << axes[axis] << ' ' << comparisons << "쌍 중 증가 "
                  << comparisons - equal[axis] - lower[axis] << ", 동률 " << equal[axis]
                  << ", 하락 " << lower[axis] << '\n';
    return comparisons == 468 && !lower[0] && !lower[1] ? 0 : 1;
} catch (const std::exception& err) {
    std::cerr << err.what() << '\n';
    return 2;
}
