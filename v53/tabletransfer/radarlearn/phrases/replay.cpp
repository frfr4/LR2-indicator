#include "phrase.hpp"
#include "../../../identifiability/events/events.hpp"
#include <fstream>
#include <iomanip>
#include <iostream>

namespace cr=chart_radar;
namespace ph=phrase_study;
int main(int argc,char** argv) try {
    if(argc!=3)throw std::runtime_error("계수 파일 및 native/joined 지정 필요");
    std::array<double,1+ph::Motions*ph::Moments> prices{};
    std::ifstream file(argv[1]);
    for(auto& v:prices)if(!(file>>v) || !std::isfinite(v) || v<0.)throw std::runtime_error("계수 오류");
    std::cout<<std::setprecision(17);
    const std::string mode=argv[2];
    if(mode!="native" && mode!="joined" && mode!="native-all")throw std::runtime_error("모드 오류");
    for(std::string key;std::cin>>key;) {
        std::array<double,1+ph::Motions*ph::Moments> reading{};
        std::array<double,8> original{};
        std::string md=key;
        if(mode!="joined") {
            const std::filesystem::path path=key;
            md=path.stem().string();
            const auto in=cr::event_sidecar::read(path,cr::event_sidecar::catalogSeed(md));
            const auto base=cr::v44::scores(cr::v44::measure(in.chart,in.tempo));
            for(size_t i=0;i<original.size();++i)original[i]=base[cr::detailOrder[i]];
            reading[0]=base[cr::detailOrder[2]];
            ph::Rows rows;
            for(auto& r:in.edges)if(unsigned k=r.heads&127u)rows.emplace_back(r.t,k);
            unsigned idx=1;
            for(auto m:ph::measure(rows))for(double x:m)reading[idx++]=x;
        } else for(double& val:reading)if(!(std::cin>>val))throw std::runtime_error("누락된 특징");
        double delta_axis=0.;
        for(unsigned j=0;j<prices.size();++j)delta_axis+=prices[j]*reading[j];
        std::cout<<md;
        if(mode=="native-all") {
            for(double x:original)std::cout<<'\t'<<x;
            for(double x:reading)std::cout<<'\t'<<x;
        }
        std::cout<<'\t'<<delta_axis<<'\n';
    }
    return std::cin.eof() && std::cout.good()?0:1;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
