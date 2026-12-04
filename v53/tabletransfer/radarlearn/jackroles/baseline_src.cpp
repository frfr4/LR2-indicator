#include "model44.hpp"
#include <iomanip>
#include <iostream>

namespace cr=chart_radar;
namespace v=cr::v53;
int main() try {
    std::cout<<std::setprecision(17);
    std::string md,path;
    double jack,chord;
    while(std::cin>>md>>path>>jack>>chord) {
        cr::RadarTempo timing;
        const auto decoded=cr::decodeChart(path,7,unsigned(std::stoul(md.substr(0,8),nullptr,16)),&timing);
        double main=0.;
        const auto full=cr::v37::timeline(decoded,timing,main);
        const auto keys=v::independent::keyboard(decoded,timing);
        const auto rawKeys=v::tempo_q::source(keys);
        const auto act=v::open_n::observe(keys,v::cadence::live(full,decoded.notes),full,decoded.total);
        const auto pre=v::open_n::points(v::independent::Coordination,act[v::independent::Coordination]);
        std::vector<v::tempo_q::Sample> onsets;
        for(const auto& row:full)onsets.push_back({std::nearbyint(row.t*1.e6)*1.e-6,unsigned(row.keys)&127u,bool(row.scratch)});
        const auto load=v::balance::measure(rawKeys,onsets,cr::defaultGaugeTotal(cr::gaugeNoteCount(decoded)));
        const auto tech=v::balance::scaled(1,pre,load.peak[1],load.work[1]);
        if(jack<0) {
            const auto costs=v::tempo_q::measure(rawKeys,decoded.total);
            jack=v::balance::scaled(3,costs[0],0.,0.);chord=v::balance::scaled(4,costs[1],0.,0.);
        }
        std::cout<<md<<'\t'<<tech<<'\t'<<jack<<'\t'<<chord<<'\n';
    }
    return std::cin.eof()?0:2;
} catch(std::exception const& e) {std::cerr<<e.what()<<"\n";return 3;}
