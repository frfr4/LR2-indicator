// 기존 v53S 전곡 판정 모형의 지력과 시계를 고정하고, 지정 구간에 HARD 80%로 진입한다.
#include "../../../../identifiability/events/events.hpp"
#include <iomanip>
#include <iostream>

namespace cr = chart_radar;
namespace g = cr::gauge47;

struct Range { double start, end; };

int main(int argc, char** argv) try {
    if (argc != 6) throw std::invalid_argument("probe MD5.bms A_start A_end B_start B_end");
    const std::filesystem::path path(argv[1]);
    const auto md = path.stem().string();
    const auto data = cr::event_sidecar::read(path,cr::event_sidecar::catalogSeed(md));
    const auto& chart = data.chart;
    const auto track = g::timeline(chart,data.tempo);
    if (track.heads.empty()) throw std::runtime_error("빈 채보");
    const auto stats = g::measure(chart,data.tempo);
    const auto rule = g::rule(int(track.heads.size()),chart.total>=1.?int(chart.total):int(cr::defaultGaugeTotal(track.heads.size())));
    const double skill = stats[g::HardCap];
    const std::array<Range,2> ranges{{{std::stod(argv[2]),std::stod(argv[3])},
                                      {std::stod(argv[4]),std::stod(argv[5])}}};
    std::cout << std::setprecision(14) << "phase\tregion\theads\tminimum\tend\tmiss\tbad\tgood\tgreat\n";
    for (int phase=0; phase<67; ++phase) {
        const auto limits = g::thresholds(track,phase,stats[g::GreatWindow],stats[g::GoodWindow]);
        for (size_t region=0; region<ranges.size(); ++region) {
            const auto r = ranges[region];
            if (!(r.start >= 0 && r.start < r.end)) throw std::invalid_argument("잘못된 구간");
            // 입장 HP만 재설정한다. 앞에서 이어진 손/행 부하와 결정론적 오차는 전곡 그대로다.
            g::Health hp;
            hp.hard = 80.;
            double lowest = hp.hard;
            std::array<int,4> counts{};
            for (size_t i=0;i<track.heads.size();++i) {
                const double time = chart.notes.front().start+track.heads[i].time;
                if (time+1e-8<r.start || time+1e-8>=r.end) continue;
                const auto& th=limits[i];
                const auto judge = skill>=th.great ? g::Great : skill<th.contact ? g::Miss : skill<th.good ? g::Bad : g::Good;
                hp.hit(judge,rule);
                ++counts[judge];
                lowest=std::min(lowest,hp.hard);
            }
            const int n=counts[0]+counts[1]+counts[2]+counts[3];
            if (!n) throw std::invalid_argument("구간에 판정음 없음");
            std::cout<<phase<<'\t'<<(region==0?'A':'B')<<'\t'<<n<<'\t'<<lowest<<'\t'<<hp.hard;
            for (int c:counts) std::cout<<'\t'<<c;
            std::cout<<'\n';
        }
    }
} catch (const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
