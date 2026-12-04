#include "model44.hpp"
#include "roles.hpp"
#include <iostream>
#include <iomanip>
#include <filesystem>
using namespace chart_radar;
namespace c=v53::chordstudy;
namespace f=v53::fingering;
namespace r=v53::axisroles;

int main(int argc,char** argv) try {
    if(argc<9) return 1;
    const double moment=std::stod(argv[1]),power=std::stod(argv[2]);
    r::Prices prices{};
    for(size_t j=0;j<prices.size();++j) prices[j]=std::stod(argv[3+j])/std::pow(10.,power);
    std::vector<c::Geometry> maps;
    for(const char* order:f::orders)
        for(bool pad:{false,true}) maps.emplace_back(f::Map(order,pad));
    std::cout<<std::setprecision(15);
    for(int i=8;i<argc;++i){
        const std::filesystem::path path(argv[i]);
        RadarTempo tempo;
        const auto chart=decodeChart(path,7,0,&tempo);
        const auto keys=v53::tempo_q::source(v53::independent::keyboard(chart,tempo));
        auto emit=[&](const std::string& type,const auto& seq){
            std::vector<c::Event> rows;
            for(const auto& e:seq) rows.push_back({e.t,e.keys});
            const auto raw=v53::tempo_q::measure(seq,chart.total);
            const double jack=v53::balance::scaled(3,raw[0],0.,0.);
            const double chord=v53::balance::scaled(4,raw[1],0.,0.);
            r::Features mean{};
            for(const auto& map:maps){
                const auto work=r::measure(rows,map,1.);
                for(size_t j=0;j<mean.size();++j) mean[j]+=std::pow(work[j],moment)/maps.size();
            }
            for(auto& v:mean) v=std::pow(v,1./moment);
            const auto out=r::price(jack,chord,mean,prices,power);
            std::cout<<path.stem().string()<<'\t'<<type<<'\t'<<seq.size()<<'\t'<<seq.front().t
                     <<'\t'<<seq.back().t<<'\t'<<jack<<'\t'<<chord<<'\t'<<out[0]<<'\t'<<out[1]<<'\n';
        };
        if(keys.empty()) continue;
        emit("full",keys);
        size_t longest=0,tail=0,run=0;
        for(size_t row=0;row<keys.size();++row){
            run=keys[row].keys==127?run+1:0;
            if(run>longest){longest=run;tail=row+1;}
        }
        if(longest<2) continue;
        std::vector<v53::tempo_q::Sample> excerpt(keys.begin()+tail-longest,keys.begin()+tail);
        emit("all_seven",excerpt);
        for(auto& row:excerpt) row.keys=1;
        emit("one_key_control",excerpt);
        for(size_t k=0;k<excerpt.size();++k) excerpt[k].keys=k%2?42:85;
        emit("disjoint_control",excerpt);
    }
    return std::cout.good()?0:2;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 3;}
