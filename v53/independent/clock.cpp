// Recover only sub-microsecond phase differences caused by the first scratch.
#include "model44.hpp"
#include <iostream>
using namespace chart_radar;
int main(int argc,char** argv) try {
    for(int i=1;i<argc;++i) {
        std::filesystem::path file(argv[i]);
        auto md=file.stem().string();
        RadarTempo tempo;
        auto chart=decodeChart(file,7,unsigned(std::stoul(md.substr(0,8),nullptr,16)),&tempo);
        chart.notes.erase(std::remove_if(chart.notes.begin(),chart.notes.end(),
            [](const Note& n){return n.lane==7;}),chart.notes.end());
        double main=0.;
        std::cout<<md;
        for(auto& f:v37::timeline(chart,tempo,main)) if(f.keys)
            std::cout<<'\t'<<static_cast<int64_t>(std::nearbyint(f.t*1.e6))<<' '<<f.keys;
        std::cout<<'\n';
    }
    return !std::cout.good();
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
