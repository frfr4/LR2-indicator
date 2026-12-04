// Read the adopted S decoder; no note clock is inferred from difficulty labels.
#include "../../../identifiability/events/events.hpp"
#include <iomanip>
#include <iostream>
namespace events = chart_radar::event_sidecar;
int main(int argc, char** argv) try {
    if (argc != 2) return 1;
    const std::filesystem::path path(argv[1]);
    const auto t = events::read(path, events::catalogSeed(path.stem().string()));
    std::cout << std::setprecision(17) << "M " << t.chart.judgeRank << ' '
              << t.chart.total << ' ' << chart_radar::gaugeNoteCount(t.chart) << '\n';
    for (auto [beat, bpm] : t.tempo.beatTempos)
        std::cout << "B " << beat << ' ' << bpm << '\n';
    for (const auto& c : t.chart.changes)
        if (c.stop > 0) std::cout << "P " << c.time-c.stop << ' ' << c.stop << '\n';
    for (size_t i = 0; i < t.chart.notes.size(); ++i) {
        const auto& n = t.chart.notes[i];
        if (t.judged[i]) std::cout << "N " << i << ' ' << n.beat << ' '
                                 << n.start << ' ' << n.end << ' ' << n.lane+1 << '\n';
    }
} catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 2; }
