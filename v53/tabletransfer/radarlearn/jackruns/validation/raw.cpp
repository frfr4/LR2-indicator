// 실제 원본을 게임용 디코더로 열어 6배치×3속도의 반올림 전 S JACK을 측정한다.
#include "../../../../identifiability/events/events.hpp"
#include <iomanip>
#include <iostream>

namespace cr=chart_radar;
namespace es=cr::event_sidecar;
namespace tq=cr::v53::tempo_q;

int main(int argc,char** argv) try {
    const bool all=argc>1 && std::string(argv[1])=="six";
    std::cout<<std::setprecision(17)<<"md5\torder\tslow\tbase\tfast\n";
    for(std::string file;std::getline(std::cin,file);) {
        const std::filesystem::path path(file);
        const auto md=path.stem().string();
        auto src=es::read(path,es::catalogSeed(md));
        const auto clock=tq::source(cr::v53::independent::keyboard(src.chart,src.tempo));
        if(clock.empty()) throw std::runtime_error("건반 시작이 없는 대조");
        for(const std::string order:cr::v53::fingering::orders) {
            if(!all && order!="1234567") continue;
            std::cout<<md<<'\t'<<order;
            for(double speed:{.98,1.,1.02}) {
                auto layout=clock;
                for(auto& e:layout) {
                    unsigned m=0;
                    for(size_t pos=0;pos<7;++pos)
                        if(e.keys&(1u<<(order[pos]-'1')))m|=1u<<pos;
                    e.keys=m;e.t/=speed;
                }
                const auto jack=tq::measure(layout,src.chart.total)[0];
                std::cout<<'\t'<<cr::v53::balance::scaled(3,jack,0.,0.);
            }
            std::cout<<'\n';
        }
    }
    return !std::cin.eof() || !std::cout.good();
} catch(const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
