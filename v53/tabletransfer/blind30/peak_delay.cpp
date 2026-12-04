// 원래 BMS의 절대 박·시각을 보존한 고정 건반 행 구절을 S로 재생한다.
#include "../../identifiability/events/events.hpp"
#include <iomanip>
#include <iostream>
#include <set>

namespace cr = chart_radar;
namespace fg = cr::v53::fingering;

void score(const char* kind, size_t lo, size_t count, const cr::DecodedChart& c, const cr::RadarTempo& tempo) {
    const auto measured = cr::v44::measure(c, tempo);
    const auto axes = cr::v44::scores(measured);
    double effort = 0.;
    for (auto& hand : measured.hands) effort += hand[fg::Fourth][fg::Effort] / measured.hands.size();
    std::cout << kind << '\t' << lo << '\t' << count << '\t' << effort;
    for (auto pos : cr::detailOrder) std::cout << '\t' << axes[pos];
    std::cout << '\n';
}

int main(int argc, char** argv) try {
    if (argc != 2) throw std::runtime_error("MD5.bms 필요");
    const std::filesystem::path path(argv[1]);
    const auto timeline = cr::event_sidecar::read(path, cr::event_sidecar::catalogSeed(path.stem().string()));
    const auto& chart = timeline.chart;
    std::map<double,double> beat;
    for (const auto& n : chart.notes) beat.emplace(n.start,n.beat);
    std::vector<double> times;
    std::cout << std::setprecision(17);
    for (const auto& edge : timeline.edges) {
        if (!(edge.heads & 127)) continue;
        times.push_back(edge.t);
        std::cout << "key\t" << edge.t << '\t' << beat.at(edge.t) << '\t' << (edge.heads & 127) << '\n';
    }
    if (times.empty()) throw std::runtime_error("건반 입력 없음");
    score("full", 0, times.size(), chart, timeline.tempo);
    for (size_t width : {16u,32u,64u,128u}) {
        if (times.size() < width) continue;
        const size_t tail = times.size() - width, stride = width / 8;
        std::set<size_t> starts;
        for (size_t i = 0; i <= tail; i += stride) starts.insert(i);
        for (size_t i = tail;; i -= width) {
            // 격자에서 벗어난 마지막 창도, 거기서 앞선 독립 이웃 창도 정확히 계산한다.
            starts.insert(i);
            if (i < width) break;
        }
        for (auto i : starts) {
            const double a=times[i], b=times[i+width-1];
            const auto from = std::lower_bound(chart.notes.begin(),chart.notes.end(),a,
                [](const auto& n, double t) { return n.start < t; });
            const auto to = std::upper_bound(from,chart.notes.end(),b,
                [](double t, const auto& n) { return t < n.start; });
            if (std::any_of(chart.notes.begin(),from,[&](const auto& n){return n.end >= a;})
                || std::any_of(from,to,[&](const auto& n){return n.end > b;})) {
                std::cout << "skip\t" << i << '\t' << width << '\n';
                continue;
            }
            cr::DecodedChart cut{{from,to}, {}, chart.total, chart.layout, chart.judgeRank};
            for (const auto& c : chart.changes) if (c.time <= b) cut.changes.push_back(c);
            score("part",i,width,cut,timeline.tempo);
        }
    }
    return std::cout.good()?0:1;
} catch(const std::exception& e){std::cerr << e.what() << '\n'; return 2;}
