// 같은 원본을 v53S로 직접 읽어 판정 머리, 기존 스크롤 노출, 게이지 규칙을 점검한다.
#include "../../../../identifiability/events/events.hpp"
#include "gauge47.hpp"
#include <iomanip>
#include <iostream>

int main(int argc, char** argv) try {
    using namespace chart_radar;
    namespace es = chart_radar::event_sidecar;
    namespace gauge = chart_radar::gauge47;
    if (argc < 2) return 1;
    std::cout << std::setprecision(17)
              << "md5\theads\trank\ttotal\treading_exposure\treading_peak_abs_s\teasy_gain"
                 "\tgood_hard\tbad_high\tbad_low\tpoor_high\tpoor_low\tfirst_fatal_bad\tfirst_fatal_poor\n";
    for (int i = 1; i < argc; ++i) {
        const std::filesystem::path path(argv[i]);
        const std::string md = path.stem().string();
        const auto data = es::read(path, es::catalogSeed(md));
        const auto& c = data.chart;
        const int n = gaugeNoteCount(c);
        if (!n) throw std::runtime_error("empty chart");
        const int total = c.total > 0 ? c.total : int(defaultGaugeTotal(n));
        const auto r = gauge::rule(n, total);
        double main = 0.;
        const auto reading = v45::measureReading(c, v37::timeline(c, data.tempo, main));
        auto delta = [&](double hard, gauge::Judge judge) {
            gauge::Health h;
            h.hard = hard;
            h.hit(judge, r);
            return h.hard - hard;
        };
        auto firstFatal = [&](gauge::Judge j) {
            gauge::Health h;
            int count = 0;
            while (h.hard >= 2.) {
                h.hit(j, r);
                ++count;
            }
            return count;
        };
        std::cout << md << '\t' << n << '\t' << c.judgeRank << '\t' << total << '\t'
                  << reading.exposure << '\t' << (reading.peak > 0. ? c.notes.front().start + reading.peakTime : -1.)
                  << '\t' << r.gain << '\t' << delta(50.,gauge::Good) << '\t' << delta(50.,gauge::Bad)
                  << '\t' << delta(30.,gauge::Bad) << '\t' << delta(50.,gauge::Miss) << '\t' << delta(30.,gauge::Miss)
                  << '\t' << firstFatal(gauge::Bad) << '\t' << firstFatal(gauge::Miss) << '\n';
    }
} catch (const std::exception& ex) {
    std::cerr << ex.what() << '\n';
    return 2;
}
