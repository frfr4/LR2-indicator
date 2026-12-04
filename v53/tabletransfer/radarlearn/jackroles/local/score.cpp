// study-only: JACK in the original six layouts. Other skills are never repriced here.
#include "model44.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <sstream>
#include "../../../native/speed_sample.hpp"

namespace v=chart_radar::v53;
namespace tq=v::tempo_q;
using Rows=std::vector<tq::Sample>;
struct Knot { std::vector<int64_t> ticks; tq::Pair value; };

std::array<double,3> score(const Rows& placed, double total, bool check) {
    std::vector<std::vector<Knot>> knots;
    std::array<double,3> results{};
    const double speeds[]={.98,1.,1.02};
    for(unsigned s=0;s<3;++s) {
        auto keys=placed;
        for(auto& row:keys)row.t/=speeds[s];
        tq::Clock clock(keys);
        if(clock.shape.size()<2)continue;
        const auto cost=tq::integrate(clock.logRate,[&](int i){
            if(knots.size()<=size_t(i))knots.resize(i+1);
            const double u=tq::origin+i*tq::step,stretch=std::exp(-u);
            std::vector<int64_t> ticks;
            ticks.reserve(clock.shape.size());
            for(const auto& row:clock.shape)ticks.push_back(int64_t(std::nearbyint((row.t*stretch)*1.e6)));
            for(const auto& old:knots[i])if(old.ticks==ticks)return old.value;
            const auto val=speed_audit::sample(clock,u,total);
            knots[i].push_back({std::move(ticks),val});
            return val;
        });
        if(check) {
            const auto official=tq::measure(keys,total);
            for(size_t j=0;j<2;++j)if(std::abs(official[j]-cost[j])>1.e-9)
                throw std::runtime_error("specialized/native disagreed");
        }
        results[s]=v::balance::scaled(3,cost[0],0.,0.);
    }
    return results;
}
int main(int argc,char** argv) try {
    if(argc!=2)throw std::runtime_error("home | other | six | check");
    const std::string mode=argv[1];
    if(mode!="home"&&mode!="other"&&mode!="six"&&mode!="check")throw std::runtime_error("invalid mode");
    std::cout<<std::setprecision(17);
    for(std::string line;std::getline(std::cin,line);) {
        const auto tab=line.find('\t');
        if(tab==std::string::npos)throw std::runtime_error("md5 and path required");
        const auto md=line.substr(0,tab);
        chart_radar::RadarTempo timing;
        const auto chart=chart_radar::decodeChart(line.substr(tab+1),7,unsigned(std::stoul(md.substr(0,8),nullptr,16)),&timing);
        const auto source=tq::source(v::independent::keyboard(chart,timing));
        std::cout<<md;
        for(std::string order:v::fingering::orders) {
            if(mode=="home"&&order!="1234567")continue;
            if(mode=="other"&&order=="1234567")continue;
            unsigned remap[128]={};
            for(unsigned mask=1;mask<128;++mask)for(unsigned j=0;j<7;++j)
                if(mask&(1u<<(order[j]-'1')))remap[mask]|=1u<<j;
            auto placed=source;
            for(auto& row:placed)row.keys=remap[row.keys];
            for(double x:score(placed,chart.total,mode=="check"))std::cout<<'\t'<<x;
        }
        std::cout<<'\n';
    }
    return std::cin.eof()&&std::cout.good()?0:2;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 3;}
