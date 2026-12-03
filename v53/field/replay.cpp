#include "model44.hpp"
#include "field.hpp"
#include <iomanip>
#include <iostream>
using namespace chart_radar;
using namespace chart_radar::v53;

template<class Keys,class Full>
void emit(const std::string& md,const Keys& keys,const Motion& hand,const Full& rows,double total) {
    const auto x=field::observe(keys,hand,rows,total);
    std::cout<<md;
    for(size_t a=0;a<6;++a) {
        articulation::Reading parent{};
        std::copy_n(x[a].begin(),parent.size(),parent.begin());
        std::cout<<'\t'<<articulation::points(a,parent)<<'\t'<<x[a][field::Gesture]
                 <<'\t'<<field::reference(x[a])<<'\t'<<field::points(a,x[a]);
    }
    std::cout<<'\n';
}
int main(int argc,char** argv) try {
    std::cout<<std::setprecision(15);
    if(argc>1) {
        for(int i=1;i<argc;++i) {
            const std::filesystem::path path(argv[i]);
            auto md=path.stem().string();
            RadarTempo tempo;
            auto chart=decodeChart(path,7,unsigned(std::stoul(md.substr(0,8),nullptr,16)),&tempo);
            double main=0.;
            const auto rows=v37::timeline(chart,tempo,main);
            emit(md,independent::keyboard(chart,tempo),measureMotion(rows,chart.notes),rows,chart.total);
        }
        return std::cout.good()?0:2;
    }
    struct Event { double t; unsigned keys, scratch; };
    for(std::string md;std::cin>>md;) {
        double total;
        if(!(std::cin>>total))return 1;
        Motion hand{};
        for(auto& channel:hand.signal)for(auto& v:channel)if(!(std::cin>>v))return 1;
        size_t n;
        if(!(std::cin>>n))return 1;
        std::vector<Event> rows(n);
        for(auto& row:rows) {
            int64_t us;
            if(!(std::cin>>us>>row.keys))return 1;
            row.t=us*1.e-6;
        }
        if(!(std::cin>>n))return 1;
        std::vector<Event> full(n);
        for(auto& row:full) {
            int64_t us;
            if(!(std::cin>>us>>row.keys>>row.scratch))return 1;
            row.t=us*1.e-6;
        }
        emit(md,rows,hand,full,total);
    }
    return std::cin.eof() && std::cout.good()?0:2;
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n';return 3; }
