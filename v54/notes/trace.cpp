#include "model44.hpp"
#include "scope_candidate.hpp"
#include <iomanip>
#include <iostream>
#include <filesystem>
namespace cr=chart_radar;
namespace v=cr::v53;
namespace n=cr::v54::notes;

int main(int argc,char**argv)try {
    std::cout<<std::setprecision(17);
    for(int i=1;i<argc;++i) {
        const std::filesystem::path path(argv[i]);
        cr::RadarTempo tempo;
        const auto chart=cr::decodeChart(path,7,0,&tempo);
        const auto m=cr::v44::measure(chart,tempo);
        const auto keys=v::independent::keyboard(chart,tempo);
        const auto a=n::candidate::measure(keys,m.actions[0],m.actionLoad.peak[0],m.actionLoad.work[0]);
        const auto raw=v::transfer::gestures(keys,false),prepared=v::transfer::gestures(keys,true);
        const auto blocks=n::candidate::passages(raw,prepared);
        std::cout<<"{\"id\":\""<<path.stem().string()<<"\",\"reading\":[";
        for(size_t j=0;j<a.reading.size();++j) {if(j)std::cout<<',';std::cout<<a.reading[j];}
        std::cout<<"],\"motor\":"<<v::open_n::motor(0,a.reading)<<",\"selected_blocks\":[";
        bool first=true;
        for(const auto& block:blocks)if(block.supported) {
            if(!first)std::cout<<',';first=false;
            std::vector<v::tempo_q::Sample> rows;
            for(size_t j=block.begin;j<block.end;++j)rows.push_back({raw[j].t,raw[j].keys});
            const auto local=v::returns_o::observeAt(rows,v::Motion{},rows,chart.total);
            std::cout<<"{\"begin\":"<<raw[block.begin].t<<",\"end\":"<<raw[block.end-1].t
                <<",\"size\":"<<block.end-block.begin<<",\"reading\":[";
            for(size_t j=0;j<local[0].size();++j) {if(j)std::cout<<',';std::cout<<local[0][j];}
            std::cout<<"]}";
        }
        std::cout<<"]}\n";
    }
}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 2;}
