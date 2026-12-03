// Keep the chart fixed and replay the same heads at slightly different
// speeds. Recompute the platter channels from the modified note clocks.
#include "model44.hpp"
#include <iostream>
#include <iomanip>
using namespace chart_radar;

unsigned mirror(unsigned k) {
    unsigned result=k&~127u;
    for(int j=0;j<7;++j)if(k&(1u<<j))result|=1u<<(6-j);
    return result;
}

int main(int argc,char** argv) try {
    std::cout<<std::setprecision(15);
    for(int i=1;i<argc;++i) {
        const std::filesystem::path path(argv[i]);
        const auto md=path.stem().string();
        RadarTempo tempo;
        const auto chart=decodeChart(path,7,unsigned(std::stoul(md.substr(0,8),nullptr,16)),&tempo);
        double main=0.;
        const auto full=v37::timeline(chart,tempo,main);
        const auto keys=v53::independent::keyboard(chart,tempo);
        auto read=[&](double speed,bool reverse) {
            auto all=full;
            auto bare=keys;
            auto notes=chart.notes;
            for(auto* rows:{&bare,&all})for(auto& f:*rows) {
                f.t/=speed;
                if(reverse) {
                    f.keys=mirror(f.keys);
                    f.holds=mirror(f.holds);
                }
            }
            for(auto& n:notes) {
                n.start/=speed;n.end/=speed;
                if(reverse && n.lane>=0 && n.lane<7)n.lane=6-n.lane;
            }
            auto obs=v53::articulation::observe(bare,v53::measureMotion(all,notes),all,chart.total);
            for(double v:v53::articulation::score(obs))std::cout<<'\t'<<v;
        };
        std::cout<<md;
        read(1.,false);read(1.,true);read(.98,false);read(1.02,false);
        std::cout<<'\n';
    }
    return std::cout.good()?0:2;
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n';return 3; }
