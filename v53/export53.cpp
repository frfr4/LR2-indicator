#include "model44.hpp"
#include "presentation.hpp"
#include "hand53.hpp"
#include <fstream>
#include <iomanip>
#include <iostream>
using namespace chart_radar;
int main(int argc,char** argv) try {
    if(argc!=4)return 1;
    std::ifstream list(argv[1]);std::ofstream out(argv[3]);out<<std::setprecision(13);
    for(std::string id;list>>id;){
        const auto path=std::filesystem::path(argv[2])/(id+".bms");
        if(!std::filesystem::exists(path))continue;
        RadarTempo tempo;
        auto chart=decodeChart(path,7,unsigned(std::stoul(id.substr(0,8),nullptr,16)),&tempo);
        double main=0.;const auto frames=v37::timeline(chart,tempo,main);
        const auto hand=v53::measureMotion(frames,chart.notes);
        // Scratch-ablated reference. The retained keys keep their actual BMS timestamps.
        auto bare=chart;bare.notes.erase(std::remove_if(bare.notes.begin(),bare.notes.end(),[](const Note& n){return n.lane==7;}),bare.notes.end());
        bare.judgeRank=2;bare.total=0.;
        const auto m=v44::measure(bare,tempo);
        const auto axes=v44::scores(m);
        const auto raw=v47::patternAxes(m,v47::physicalAxes(m.human,m,m.scratch,m.stagger));
        out<<id;
        for(auto a:detailOrder)out<<'\t'<<axes[a];
        for(auto a:detailOrder)out<<'\t'<<raw[a];
        for(double v:{m.pattern.distributed,m.pattern.repeated,m.pattern.coordinated,m.heads,m.duration})out<<'\t'<<v;
        for(const auto& a:hand.signal)for(double v:a)out<<'\t'<<v;
        for(double v:hand.fourStart)out<<'\t'<<v;
        out<<'\t'<<hand.unclassified;
        for(double v:v47::miniJacks(frames))out<<'\t'<<v;
        out<<'\t'<<hand.coupled;
        const auto physical=v47::physicalAxes(m.human,m,m.scratch,m.stagger);
        for(double v:v52::physicalInputs(m,physical,raw))out<<'\t'<<v;
        out<<'\n';
    }
    return out.good()?0:2;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 3;}
