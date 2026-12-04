// S 선곡 경로의 디코더와 계산기를 사용한다. 합성 채보 쌍의 집계만 출력한다.
#include "model44.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>

using namespace chart_radar;

struct Snapshot {
    v44::Sections sections;
    v53::Motion motion;
    Scores scores;
    std::array<double,2> lamps;
    int heads, changes, votes;
    int64_t keyTicks, deckTicks, overlappingRows;
    double main, lastOnset, scratchHoldRate;
    std::vector<std::tuple<int,double,double>> keyHeads;
};

Snapshot snapshot(const std::filesystem::path& file) {
    RadarTempo timing;
    const auto seed = unsigned(std::stoul(file.stem().string().substr(0,8), nullptr, 16));
    const auto chart = decodeChart(file, 7, seed, &timing);
    double bpm = 0.;
    const auto frames = v37::timeline(chart, timing, bpm);
    const auto s = v44::measure(chart,timing);
    Snapshot out{s, v53::measureMotion(frames,chart.notes), v44::scores(s),
        v53::player_s::estimate(s,chart.judgeRank,v53::conversion::neutralActions(s)),
        gaugeNoteCount(chart), int(chart.changes.size()), 0, 0, 0, 0, bpm, frames.back().t,
        v53::cadence::live(frames,chart.notes).holdRate, {}};
    for (const auto& vote : timing.mainVotes) out.votes += vote.second;
    for (const auto& n : chart.notes) {
        out.keyHeads.emplace_back(n.lane,n.beat,n.start);
        const auto duration = std::llround(1000000.*(n.end-n.start));
        (n.lane == 7 ? out.deckTicks : out.keyTicks) += duration;
        if (duration > 0)
            for (const auto& row : frames)
                if (n.start < row.t+chart.notes.front().start-1e-9 &&
                    n.end > row.t+chart.notes.front().start+1e-9) ++out.overlappingRows;
    }
    return out;
}

int main(int argc, char** argv) try {
    if (argc != 3) throw std::runtime_error("합성 BMS 두 개가 필요합니다");
    const auto a = snapshot(argv[1]), b = snapshot(argv[2]);
    std::cout << std::setprecision(17)
              << a.heads << '\t' << b.heads << '\t' << a.keyTicks << '\t' << b.keyTicks
              << '\t' << a.deckTicks << '\t' << b.deckTicks << '\t' << a.overlappingRows << '\t' << b.overlappingRows
              << '\t' << a.changes << '\t' << b.changes << '\t' << a.votes << '\t' << b.votes
              << '\t' << a.main << '\t' << b.main << '\t' << a.lastOnset << '\t' << b.lastOnset
              << '\t' << (a.sections.hands==b.sections.hands) << '\t' << (a.sections.sequence==b.sections.sequence)
              << '\t' << (a.motion.signal==b.motion.signal) << '\t' << (a.scores==b.scores)
              << '\t' << b.scores[Soflan]-a.scores[Soflan] << '\t' << b.scores[Scratch]-a.scores[Scratch]
              << '\t' << b.lamps[0]-a.lamps[0] << '\t' << b.lamps[1]-a.lamps[1]
              << '\t' << a.scratchHoldRate << '\t' << b.scratchHoldRate << '\t' << (a.keyHeads==b.keyHeads) << '\n';
} catch (const std::exception& err) {
    std::cerr << err.what() << '\n';
    return 1;
}
