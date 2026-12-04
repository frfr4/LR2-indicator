// 실제 S 디코더가 판정하는 개별 건반의 위치·시각, BPM과 STOP을 기록한다.
#include "../../../../identifiability/events/events.hpp"
#include <iomanip>
#include <iostream>
namespace events = chart_radar::event_sidecar;
int main(int argc, char** argv) try {
    if (argc != 2) return 1;
    const std::filesystem::path path(argv[1]);
    auto timeline = events::read(path, events::catalogSeed(path.stem().string()));
    std::cout << std::setprecision(17);
    for (auto [beat,bpm] : timeline.tempo.beatTempos)
        std::cout << "B " << beat << " " << bpm << "\n";
    for (auto change : timeline.chart.changes)
        if (change.stop > 0) std::cout << "P " << change.time-change.stop << " " << change.stop << "\n";
    for (size_t i = 0; i < timeline.chart.notes.size(); ++i) {
        const auto& n = timeline.chart.notes[i];
        if (timeline.judged[i]) std::cout << "N " << n.beat << " " << n.start << " " << n.end << " " << n.lane+1 << "\n";
    }
} catch (const std::exception& exc) { std::cerr << exc.what() << "\n"; return 2; }
