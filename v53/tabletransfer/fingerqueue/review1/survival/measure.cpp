// 판정 시계와 손별 하중은 같은 BMS 시드를 쓴 S의 기존 함수를 사용한다.
#include "../../../../identifiability/events/events.hpp"
#include "../../../../endingstudy/ending.hpp"
#include <iomanip>
#include <iostream>
namespace cr = chart_radar;
namespace es = cr::event_sidecar;
namespace hand = cr::v53::fingering;
namespace endstudy = ending_study;

int main(int argc, char** argv) try {
    bool details = argc == 2 && std::string(argv[1]) == "--rows";
    if (argc != 1 && !details) return 2;
    std::cout << std::setprecision(17);
    for (std::string path; std::getline(std::cin,path);) {
        auto md5 = std::filesystem::path(path).stem().string();
        auto s = es::read(path,es::catalogSeed(md5));
        std::vector<endstudy::Row> rows;
        std::vector<double> times;
        int keyHeads=0;
        for (auto e : s.edges) if (e.heads) {
            unsigned keys = e.heads & 127;
            rows.push_back({e.t,keys,e.heads>>7});
            if (keys) {
                times.push_back(e.t);
                keyHeads += hand::count(keys);
            }
        }
        if (times.size()<16) throw std::runtime_error("16 타건행 미만");
        int n=cr::gaugeNoteCount(s.chart);
        int total = s.chart.total>=1 ? int(s.chart.total) : int(cr::defaultGaugeTotal(n));
        auto rule=cr::gauge47::rule(n,total);
        std::cout << md5 << '\t' << rows.front().time << '\t' << rows.back().time
                  << '\t' << n << '\t' << keyHeads << '\t' << times.size()
                  << '\t' << total << '\t' << rule.gain << '\t' << rule.poor
                  << '\t' << cr::gauge47::poorBudget(rule);
        for (int width : {4,8,16}) {
            double fastest=0;
            for (size_t i=width-1;i<times.size();++i)
                fastest=std::max(fastest,(width-1)/(times[i]-times[i-width+1]));
            std::cout << '\t' << fastest;
        }
        std::cout << '\n';
        if (!details) continue;
        std::vector<std::vector<endstudy::Load>> layouts;
        for (bool pad:{false,true}) for (auto order:hand::orders)
            layouts.push_back(endstudy::measure(rows,hand::Map(order,pad),pad));
        for (size_t i=0;i<rows.size();++i) {
            const auto& r=rows[i];
            std::cout << "ROW\t" << r.time << '\t' << r.keys << '\t' << r.wheel;
            for (const auto& layout:layouts) {
                const auto& a=layout[i];
                std::cout << '\t' << a.notes[0]*a.work[0]+a.notes[1]*a.work[1];
            }
            std::cout << '\n';
        }
    }
    return 0;
} catch (const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
