// BMS를 한 번 해독한 뒤 각 레인 배치에서 실제 시각을 바꿔 역할을 재검산한다.
#include "../roles.hpp"
#include "../../jackruns/read.hpp"
#include <iomanip>
#include <iostream>

namespace jr = chart_radar::v53::jackruns;
#ifdef JACKROLES_V1
namespace role = chart_radar::v53::jackroles_v1;
#else
namespace role = chart_radar::v53::jackroles;
#endif
namespace f = chart_radar::v53::fingering;

int main(int argc,char** argv) try {
    const bool controls = argc==2 && std::string(argv[1])=="--controls";
    if(argc>1 && !controls) throw std::runtime_error("알 수 없는 검사 모드");
    std::cout << std::setprecision(17);
    for(std::string line;std::getline(std::cin,line);) {
        const std::filesystem::path path=line;
        const auto rows=jr::read(path);
        const auto key=path.stem().string();
        if(!controls) std::cout<<key;
        unsigned changed=0;
        double maxRel=0.;
        for(const auto& order:f::orders) {
            const auto placed=jr::reorder(rows,order);
            const auto reference=role::measure(placed);
            for(double speed:{.98,1.,1.02}) {
                auto actual=placed;
                for(auto& row:actual) row.t/=speed;
                const auto all=role::measureAll(actual);
                const auto v=all.mean();
                const auto costs=std::array{v.short_handoff,v.chord_core,v.long_anchor};
                const auto baseline=std::array{reference.short_handoff,reference.chord_core,reference.long_anchor};
                for(size_t k=0;k<costs.size();++k) {
                    if(!std::isfinite(costs[k])||costs[k]<0.) throw std::runtime_error("유효하지 않은 역할 비용");
                    maxRel=std::max(maxRel,std::abs(costs[k]-speed*baseline[k])/(1.+baseline[k]));
                }
                if(v.short_events!=reference.short_events || v.chord_events!=reference.chord_events ||
                   v.anchor_events!=reference.anchor_events) ++changed;
                if(!controls) {
                    for(double x:costs) std::cout<<'\t'<<x;
                } else {
                    for(size_t k=0;k<all.layouts.size();++k) {
                        const auto& u=all.layouts[k];
                        std::cout<<key<<'\t'<<order<<'\t'<<k<<'\t'<<speed<<'\t'<<u.short_handoff<<'\t'
                                 <<u.chord_core<<'\t'<<u.long_anchor<<'\t'<<u.short_events<<'\t'
                                 <<u.chord_events<<'\t'<<u.anchor_events<<'\n';
                    }
                }
            }
        }
        if(!controls) std::cout<<'\t'<<changed<<'\t'<<maxRel<<'\n';
    }
    return !std::cin.eof()||!std::cout.good();
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
