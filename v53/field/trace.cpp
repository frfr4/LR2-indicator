// A diagnostic ablation only. Grouping remains enabled in game scoring.
#include "model44.hpp"
#include <iostream>
#include <iomanip>
using namespace chart_radar;
int main(int argc,char** argv) try {
    if(argc<2)return 1;
    std::cout<<"md5\tspeed\trows\tgestures\tJ_DELAY_without_grouping\tJ_DELAY\tL_DELAY\n";
    for(int i=1;i<argc;++i) {
        const std::filesystem::path path(argv[i]);
        const auto md=path.stem().string();
        RadarTempo tempo;
        const auto chart=decodeChart(path,7,unsigned(std::stoul(md.substr(0,8),nullptr,16)),&tempo);
        double main=0.;
        const auto full=v37::timeline(chart,tempo,main);
        const auto keys=v53::independent::keyboard(chart,tempo);
        for(double speed:{.98,1.,1.02}) {
            auto all=full;
            auto bare=keys;
            auto notes=chart.notes;
            for(auto* rows:{&bare,&all})for(auto& f:*rows)f.t/=speed;
            for(auto& n:notes) {n.start/=speed;n.end/=speed;}
            auto motion=v53::measureMotion(all,notes);
            auto j=[&](bool group) {
                const auto x=v53::transfer::observe(bare,motion,all,chart.total,group);
                return v53::transfer::points(2,x[2]);
            };
            const auto obs=v53::field::observe(bare,motion,all,chart.total);
            std::cout<<md<<'\t'<<speed<<'\t'<<bare.size()<<'\t'
                <<v53::transfer::gestures(bare,true).size()<<'\t'<<j(false)<<'\t'<<j(true)<<'\t'
                <<v53::field::points(2,obs[2])<<'\n';
        }
    }
    return std::cout.good()?0:2;
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n';return 3; }
