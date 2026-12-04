#include <iostream>
#include <fstream>
#include <iomanip>
#include "flex.hpp"
#include "../events/events.hpp"

int main(int argc,char** argv) try {
    using namespace flex_study;
    controls();
    std::ios::sync_with_stdio(false);std::cin.tie(nullptr);std::cout<<std::setprecision(16);
    if(argc==3) {
        std::ifstream manifest(argv[2]);
        for(std::string md;manifest>>md;) {
            const auto data=chart_radar::event_sidecar::read(std::filesystem::path(argv[1])/(md+".bms"),
                                                             chart_radar::event_sidecar::catalogSeed(md));
            emit(md,data.edges,data.chart.total);
        }
        return manifest.eof()&&std::cout.good()?0:1;
    }
    if(argc!=1)return 1;
    for(std::string md;std::cin>>md;) {
        double total,unused;
        if(!(std::cin>>total))return 1;
        for(int j=0;j<72;++j)if(!(std::cin>>unused))return 1;
        std::size_t n;
        if(!(std::cin>>n))return 1;
        for(std::size_t i=0;i<n;++i)if(!(std::cin>>unused>>unused))return 1;
        if(!(std::cin>>n))return 1;
        std::vector<Edge> rows(n);
        for(auto& e:rows) {
            int64_t us;unsigned key,deck;
            if(!(std::cin>>us>>key>>deck)||key>127||deck>1||!(key||deck))return 1;
            e.t=us*1.e-6;e.heads=key|(deck<<7);
        }
        emit(md,rows,total);
    }
    return std::cin.eof()&&std::cout.good()?0:1;
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
