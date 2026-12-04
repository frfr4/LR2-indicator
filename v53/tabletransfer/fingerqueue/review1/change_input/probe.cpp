#include "../../../../identifiability/events/events.hpp"
#include <iomanip>
#include <iostream>

namespace cr = chart_radar;
namespace es = cr::event_sidecar;

std::array<double, 2> lamp(const cr::v44::Sections& sections) {
    return cr::v53::player_s::estimate(sections, sections.judgeRank,
                                      cr::v53::conversion::neutralActions(sections));
}

int main() try {
    std::cout << std::setprecision(17);
    std::cout << "md5\tcommands\theads\tsoflan\tmuted_soflan\teasy\thard"
                 "\tmuted_easy\tmuted_hard\tscalar_easy\tscalar_hard\n";
    for (std::string file; std::getline(std::cin, file);) {
        const std::filesystem::path path(file);
        const auto key = path.stem().string();
        auto source = es::read(path, es::catalogSeed(key));
        auto original = cr::v44::measure(source.chart, source.tempo);
        const auto base = lamp(original);
        const auto changes = source.chart.changes.size();
        // 타건 절대 시각과 음악의 박자/BPM 지도는 디코딩이 끝난 같은 객체를 사용한다.
        source.chart.changes.clear();
        const auto muted = cr::v44::measure(source.chart, source.tempo);
        if (original.heads != muted.heads || original.total != muted.total ||
            original.duration != muted.duration || original.judgeRank != muted.judgeRank)
            throw std::runtime_error("원본 게이지/시각 조건 불일치");
        const auto counter = lamp(muted);
        const auto scroll = cr::v44::scores(original)[cr::Soflan];
        const auto mutedScroll = cr::v44::scores(muted)[cr::Soflan];
        // gauge_r.hpp가 8축에서 직접 읽는 human[a][6] 중 SOF-LAN만 대체한다.
        original.human[cr::Soflan][6] = muted.human[cr::Soflan][6];
        const auto scalar = lamp(original);
        for (auto value : {scroll, mutedScroll, base[0], base[1], counter[0], counter[1], scalar[0], scalar[1]})
            if (!std::isfinite(value)) throw std::runtime_error("비유한 측정값");
        std::cout << key << '\t' << changes << '\t' << original.heads << '\t'
                  << scroll << '\t' << mutedScroll << '\t' << base[0] << '\t' << base[1]
                  << '\t' << counter[0] << '\t' << counter[1] << '\t' << scalar[0] << '\t' << scalar[1] << '\n';
    }
    return std::cin.eof() && std::cout.good() ? 0 : 1;
} catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
