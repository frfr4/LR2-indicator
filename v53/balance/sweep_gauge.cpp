#include "model44.hpp"
#include <fstream>
#include <iomanip>
#include <iostream>
#include <set>
#include <filesystem>
using namespace chart_radar;
int main(int argc,char** argv) try {
    if(argc<2)return 1;
    std::cout<<std::setprecision(12)<<"case\theads\tTOTAL\tdefault\tgain\tpoor\tbudget\tEASY\tHARD\n";
    int checks=0;
    for(int k=1;k<argc;++k) {
        const std::filesystem::path path=argv[k];
        const auto id=path.stem().string();
        RadarTempo tempo;
        auto chart=decodeChart(path,7,0,&tempo);
        auto m=v44::measure(chart,tempo);
        auto actions=v53::conversion::neutralActions(m);
        const int n=int(m.heads),normal=int(m.normalTotal);
        double bpm=0.;
        const auto frames=v37::timeline(chart,tempo,bpm);
        std::set<int> totals={6,49,50,51,64,79,80,96,97,100,120,150,200,220,239,240,241,250,300,
                              normal-1,normal,normal+1,400,500,600,700,1000,2000,5000,10000};
        for(int h=1;h<=10;++h)for(int off:{-1,0,1})totals.insert(80+16*h+off);
        double lastLoss=0.,lastHard=0.,lastEasy=0.;
        int prev=0;
        for(int t:totals) {
            chart.total=t;
            m.total=t;
            m.gaugePath=gauge47::measure(chart,tempo);
            m.recovery=v53::debt::measure(frames,t,n);
            const auto r=gauge47::rule(n,t);
            m.poor=r.poor;m.gaugeFlags=t<50?8:0;
            const auto z=v53::conversion::estimate(m,chart.judgeRank,actions);
            const auto rounded=v44::chartLamps(m,chart.judgeRank);
            if(!std::isfinite(z[0])||!std::isfinite(z[1])||(t<50&&rounded.easy!=-1.))return 2;
            if(prev) {
                if((prev>=50 && z[0]>lastEasy+1.e-8) || z[1]>lastHard+1.e-8 ||
                   (lastLoss==r.poor && std::abs(z[1]-lastHard)>1.e-8)) {
                    std::cerr<<id<<" reversal "<<prev<<" -> "<<t<<" "<<lastEasy<<" "<<z[0]<<" "<<lastHard<<" "<<z[1]<<'\n';
                    return 3;
                }
                ++checks;
            }
            std::cout<<id<<'\t'<<n<<'\t'<<t<<'\t'<<normal<<'\t'<<r.gain<<'\t'<<r.poor<<'\t'
                     <<gauge47::poorBudget(r)<<'\t'<<rounded.easy<<'\t'<<rounded.hard<<'\n';
            prev=t;lastLoss=r.poor;lastHard=z[1];lastEasy=z[0];
            if(t==normal || t==49 || t==50 || t==239 || t==240 || t==5000) {
                auto fresh=v44::measure(chart,tempo);
                auto l=v44::chartLamps(fresh,chart.judgeRank);
                if(l.easy!=rounded.easy || l.hard!=rounded.hard)throw std::runtime_error("full header mismatch "+id);
                if(t==normal)for(double header:{0.,-1.,double(normal)+.9}) {
                    auto blank=chart;blank.total=header;
                    auto fallback=v44::chartLamps(v44::measure(blank,tempo),blank.judgeRank);
                    if(fallback.easy!=l.easy || fallback.hard!=l.hard)throw std::runtime_error("default mismatch "+id);
                }
            }
        }
    }
    std::cerr<<checks<<" adjacent TOTAL comparisons\n";
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 4;}
