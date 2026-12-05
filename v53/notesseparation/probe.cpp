// Audit the deployed S path, preserving its native chart clock and source data.
#include "model44.hpp"
#include "notes_input.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>

namespace cr=chart_radar;
namespace v=cr::v53;

void values(const char* key,const cr::Scores& scores) {
    std::cout<<",\""<<key<<"\":[";
    bool first=true;
    for(auto a:cr::detailOrder) {
        if(!first)std::cout<<',';
        first=false;std::cout<<scores[a];
    }
    std::cout<<']';
}
void diagnostics(const v::field::Reading& x,double peak,double work) {
    namespace n=v::open_n;
    const double raw=n::motor(v::independent::Flow,x);
    const double base=n::specific(v::independent::Flow,x,n::motorMap(raw));
    const double pressure=n::pressure(x);
    const double fit=n::core(v::independent::Flow,x,base,pressure);
    const double rate=v::range_m::rate(v::independent::Flow,x);
    const double repeat=n::ref::points*std::sqrt(.5*rate)*v::upper::ramp((rate-.55)/.90);
    const double ratio=std::sqrt(raw/n::ref::motor*pressure/n::ref::pressure);
    const double intensity=n::ref::points*std::pow(ratio,1.65);
    const double source=n::points(v::independent::Flow,x);
    const auto& b=v::balance::coeff[0];
    const double main=source*(b[0]+b[1]*std::log1p(source/v::balance::centre));
    const double rateTerm=b[2]*std::sqrt(source*v::balance::units[0][0]*std::pow(peak,1.4));
    const double doseTerm=b[3]*std::sqrt(source*v::balance::units[0][1]*std::pow(work,.65));
    std::cout<<",\"notes_path\":{\"motor\":"<<raw<<",\"specific\":"<<base
        <<",\"pressure\":"<<pressure<<",\"fit\":"<<fit<<",\"rate\":"<<rate
        <<",\"repeat\":"<<repeat<<",\"intensity\":"<<intensity
        <<",\"unit\":"<<x[v::field::Unit]<<",\"risk\":"<<x[v::field::Risk]
        <<",\"gesture\":"<<x[v::field::Gesture]<<",\"source\":"<<source
        <<",\"balance_main\":"<<main<<",\"balance_rate\":"<<rateTerm
        <<",\"balance_work\":"<<doseTerm<<",\"load_peak\":"<<peak
        <<",\"load_work\":"<<work<<'}';
    auto stripped=x;
    for(size_t i=0;i<24;++i)stripped[v::together::Pressure+i]=0.;
    std::cout<<",\"diagnostic_zero_common_pressure\":"
        <<v::balance::scaled(0,n::points(0,stripped),peak,work);
}

int main(int argc,char** argv) try {
    std::cout<<std::setprecision(17);
    for(int arg=1;arg<argc;++arg) {
        const std::filesystem::path path(argv[arg]);
        cr::RadarTempo tempo;
        const auto chart=cr::decodeChart(path,7,0,&tempo);
        const auto m=cr::v44::measure(chart,tempo);
        const auto scores=cr::v44::scores(m);
        const auto lamps=cr::v44::chartLamps(m,chart.judgeRank);
        std::cout<<"{\"id\":\""<<path.stem().string()<<"\",\"heads\":"<<m.heads
                 <<",\"total\":"<<m.total<<",\"judge\":"<<chart.judgeRank
                 <<",\"easy\":"<<lamps.easy<<",\"hard\":"<<lamps.hard;
        values("s",scores);
        diagnostics(m.actions[0],m.actionLoad.peak[0],m.actionLoad.work[0]);
        const auto keys=v::independent::keyboard(chart,tempo);
        double mainBpm=0.;
        const auto full=cr::v37::timeline(chart,tempo,mainBpm);
        auto candidate=m;
        candidate.actions[0]=v::notes_input::assist(keys,m.actions[0]);
        values("assist_candidate",cr::v44::scores(candidate));
        const auto assistLamps=cr::v44::chartLamps(candidate,chart.judgeRank);
        std::cout<<",\"assist_gauge_if_shared\":["<<assistLamps.easy<<','<<assistLamps.hard<<']';
        candidate.actions[0]=v::notes_input::sourceClock(keys,v::cadence::live(full,chart.notes),full,chart.total);
        values("input_candidate",cr::v44::scores(candidate));
        const auto strictLamps=cr::v44::chartLamps(candidate,chart.judgeRank);
        std::cout<<",\"source_clock_gauge_if_shared\":["<<strictLamps.easy<<','<<strictLamps.hard<<']';
        std::cout<<",\"candidate_flow_a\":"<<candidate.actions[0][v::transfer::A]
                 <<",\"candidate_flow_b\":"<<candidate.actions[0][v::transfer::B]
                 <<",\"s_flow_a\":"<<m.actions[0][v::transfer::A]
                 <<",\"s_flow_b\":"<<m.actions[0][v::transfer::B];
        const auto raw=v::transfer::gestures(keys,false);
        const auto grouped=v::transfer::gestures(keys,true);
        std::cout<<",\"original_rows\":"<<raw.size()<<",\"grouped_rows\":"<<grouped.size();
        std::cout<<"}\n";
    }
    return !std::cout.good();
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 2;}
