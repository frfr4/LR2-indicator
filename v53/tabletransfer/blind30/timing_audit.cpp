#include "model44.hpp"
#include <iomanip>
#include <iostream>

namespace cr=chart_radar;

int main(int argc,char** argv) try {
    if(argc<2)throw std::runtime_error("MD5.bms 입력 필요");
    std::cout<<std::setprecision(17);
    for(int i=1;i<argc;++i) {
        std::filesystem::path path=argv[i];
        const auto key=path.stem().string();
        cr::RadarTempo timing;
        const auto chart=cr::decodeChart(path,7,unsigned(std::stoul(key.substr(0,8),nullptr,16)),&timing);
        if(chart.notes.empty())throw std::runtime_error("SP7 판정 입력 없음");
        double main=0.;
        const auto frames=cr::v37::timeline(chart,timing,main);
        const auto sections=cr::v44::measure(chart,timing);
        const auto& read=sections.scrollReading;
        const auto energy=cr::v46::visualEnergy(read.context);
        const auto before=cr::v53::open_n::reading(read.dose(),energy);
        const auto peak=sections.human[cr::Soflan][6],work=sections.human[cr::Soflan][7];
        const auto raw=cr::v53::balance::scaled(7,before,peak,work);
        const auto final=cr::v44::scores(sections)[cr::Soflan];
        if(std::round(raw*100.)/100.!=final)throw std::runtime_error("SOF-LAN 식 불일치");
        std::cout<<key<<"\tmetrics\t"<<chart.notes.front().start<<'\t'<<chart.notes.back().start<<'\t'<<frames.size()<<'\t'
                 <<main<<'\t'<<read.peak<<'\t'<<read.sustained<<'\t'<<read.upper<<'\t'<<read.equivalentSeconds<<'\t'
                 <<read.exposure<<'\t'<<read.dose()<<'\t'<<energy<<'\t'<<before<<'\t'<<peak<<'\t'<<work<<'\t'<<raw<<'\t'<<final<<'\n';
        for(const auto& [time,bpm]:timing.tempos)std::cout<<key<<"\ttempo\t"<<time<<'\t'<<bpm<<'\n';
        for(const auto& change:chart.changes)std::cout<<key<<"\tchange\t"<<change.time<<'\t'<<change.ratio<<'\t'<<change.stop<<'\t'<<change.reversal<<'\n';
        for(const auto& f:frames)std::cout<<key<<"\tframe\t"<<chart.notes.front().start+f.t<<'\t'<<cr::v37::pop(f.keys)+int(f.scratch)<<'\t'<<unsigned(f.keys)<<'\t'<<f.scratch<<'\n';
    }
    return std::cout.good()?0:1;
} catch(const std::exception& err){std::cerr<<err.what()<<'\n';return 2;}
