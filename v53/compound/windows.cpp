// Timestamped physical contacts for independent burst, sustained and multi-action diagnostics.
#include "model44.hpp"
#include <array>
#include <iomanip>
#include <iostream>

using namespace chart_radar;
// Count local actions, not skill levels. Columns may overlap on the same row.
using Counts = std::array<int, 10>;

void emit(const std::filesystem::path& path) {
    const std::string md = path.stem().string();
    if (md.size() != 32 || md.find_first_not_of("0123456789abcdef") != std::string::npos)
        throw std::runtime_error("expected a lowercase MD5 file name");
    RadarTempo tempo;
    auto chart = decodeChart(path, 7, unsigned(std::stoul(md.substr(0,8),nullptr,16)), &tempo);
    double main = 0.;
    auto frames = v37::timeline(chart, tempo, main);
    if (frames.empty()) throw std::runtime_error("empty chart " + md);
    std::vector<Counts> events(frames.size());
    std::vector<size_t> keyRows;
    std::vector<v50::Hit> hits;
    for (size_t i = 0; i < frames.size(); ++i) {
        const auto& f = frames[i];
        events[i][4] = f.scratch != 0;
        if (f.keys) {
            const double gap = hits.empty() ? 1. : std::max(.001, f.t - hits.back().t);
            keyRows.push_back(i);
            hits.push_back({f.t, f.beat, gap, unsigned(f.keys) & 127u, unsigned(f.holds) & 127u});
        }
    }
    v51::GripLine grips;
    std::array<double,7> previous;
    previous.fill(-100.);
    for (size_t i = 0; i < hits.size(); ++i) {
        const auto& h = hits[i];
        auto& b = events[keyRows[i]];
        b[6] = v47::motorPop(h.keys & 15u);
        b[7] = v47::motorPop(h.keys & 112u);
        b[8] = v47::motorPop(h.keys & 7u);
        b[9] = v47::motorPop(h.keys & 120u);
        const bool grip = grips.strike({h.t,h.keys}).pressure >= .15;
        const bool split = v50::splitEffort(hits,i) >= .15;
        b[1] += split;
        b[3] += grip;
        b[5] += grip && split;
        for (int j = 0; j < 7; ++j) if (h.keys & (1u<<j)) {
            const double gap = h.t - previous[j];
            // Direct timing proxies. These are finger contacts, not specialist ratings.
            b[0] += gap >= .24;
            b[2] += gap <= .16;
            previous[j] = h.t;
        }
    }
    const auto row = [&](double time, const Counts& counts, unsigned keyMask) {
        std::cout << md << '\t' << time;
        for (int count : counts) std::cout << '\t' << count;
        std::cout << '\t' << keyMask << '\n';
    };
    for (size_t i = 0; i < frames.size(); ++i) row(frames[i].t, events[i], frames[i].keys & 127u);
    double end = frames.back().t;
    for (const auto& n : chart.notes) end = std::max(end, n.end - chart.notes.front().start);
    if (end > frames.back().t + 1.e-7) row(end, Counts{}, 0);
}

int main(int argc, char** argv) try {
    if (argc < 2) return 1;
    std::cout << std::fixed << std::setprecision(6) << "md5\ttime_s\tfresh_keys\tsplit_rows\tquick_rehits\tgrip_rows\tscratch_heads\tgrip_and_split_rows\tleft_center_left\tright_center_left\tleft_center_right\tright_center_right\tkey_mask\n";
    for (int i = 1; i < argc; ++i) emit(argv[i]);
    return std::cout.good() ? 0 : 2;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 3;
}
