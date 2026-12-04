// Forensic replay only. Each step replaces one input group in production order.
#include "../../identifiability/events/events.hpp"
#include <iomanip>
#include <iostream>
using namespace chart_radar;

template<class V> void get(V& x) {
    for (auto& v:x) if (!(std::cin>>v)) throw std::runtime_error("incomplete archive group");
}

int main() try {
    std::cout<<std::setprecision(17);
    for (std::string path,md;std::cin>>path>>md;) {
        auto data=event_sidecar::read(path,event_sidecar::catalogSeed(md));
        auto m=v44::measure(data.chart,data.tempo);
        auto actions=v53::conversion::neutralActions(m);
        auto emit=[&] {
            auto val=v53::player_s::estimate(m,m.judgeRank,actions);
            if (m.total<50.) val[0]=-1.;
            std::cout<<'\t'<<val[0]<<'\t'<<val[1];
        };
        // Counterfactual: preserve every original note and all other layers.
        // Only the live held-turntable overlap that clocks omit is zeroed.
        double main=0.;
        const auto full=v37::timeline(data.chart,data.tempo,main);
        const auto keys=v53::independent::keyboard(data.chart,data.tempo);
        auto without=v53::cadence::live(full,data.chart.notes);
        without.holdRate=0.;
        const auto saved=m.actions;
        m.actions=v53::returns_o::observe(keys,without,full,data.chart.total);
        const auto ablatedScratch=v44::scores(m)[Scratch];
        auto ablated=v53::player_s::estimate(m,m.judgeRank,v53::conversion::neutralActions(m));
        if (m.total<50.) ablated[0]=-1.;
        m.actions=saved;
        std::cout<<md;
        emit();
        std::array<double,297> old{};
        get(old);
        m.duration=old[29]; m.heads=old[30]; m.avgDensity=old[31];
        m.total=old[34]; m.normalTotal=old[35]; m.poor=old[36]; m.judgeRank=int(old[37]);
        emit();
        size_t j=185;
        for (auto a:detailOrder) for (auto& v:m.human[a]) v=old[j++];
        emit();
        for (auto& v:m.gaugePath) v=old[j++];
        emit();
        std::array<double,31> rich{};
        get(rich);
        std::copy_n(rich.begin()+1,actions.size(),actions.begin());
        std::array<double,8> qold{};
        get(qold);
        if (v53::transfer::logCost(m.total)==0.) {
            std::copy_n(qold.begin(),3,actions.begin()); actions[5]=qold[6];
        }
        emit();
        std::copy_n(rich.begin()+7,m.recovery.size(),m.recovery.begin());
        emit();
        get(m.actionLoad.peak); get(m.actionLoad.work); get(m.actionLoad.trace); emit();
        for (auto& p:m.hands) for (auto& moment:p) get(moment);
        emit();
        for (auto& p:m.sequence) get(p);
        emit();
        std::cout<<'\t'<<ablated[0]<<'\t'<<ablated[1]<<'\t'<<ablatedScratch<<'\n';
    }
    return std::cin.eof() && std::cout.good()?0:1;
} catch(const std::exception& error) {std::cerr<<error.what()<<'\n';return 1;}
