#include "model44.hpp"
#include "event_candidate.hpp"
#include <filesystem>
#include <iomanip>
#include <iostream>

namespace cr=chart_radar;
namespace v=cr::v53;
namespace n=cr::v54::notes;

void scores(const char* name,const cr::Scores& value) {
    std::cout<<",\""<<name<<"\":[";
    for(size_t i=0;i<cr::detailOrder.size();++i) {
        if(i)std::cout<<',';
        std::cout<<value[cr::detailOrder[i]];
    }
    std::cout<<']';
}
double display(const n::Reading& reading,double peak,double work) {
    return std::round(100.*v::balance::scaled(0,v::returns_o::points(0,reading),peak,work))/100.;
}
int main(int argc,char** argv)try {
    std::cout<<std::setprecision(17);
    for(int i=1;i<argc;++i) {
        const std::filesystem::path path(argv[i]);
        cr::RadarTempo tempo;
        const auto chart=cr::decodeChart(path,7,0,&tempo);
        const auto m=cr::v44::measure(chart,tempo);
        const auto base=cr::v44::scores(m);
        const auto lamps=cr::v44::chartLamps(m,chart.judgeRank);
        const auto keys=v::independent::keyboard(chart,tempo);
        const auto correction=n::assist(keys,m.actions[0]);
        const auto event=n::event_candidate::measure(keys,m.actions[0]);
        const auto product=n::measure(keys,m.actions[0],m.actionLoad.peak[0],m.actionLoad.work[0]);
        if(product.reading!=event.reading || product.peak!=event.peak || product.work!=event.work || !product.available)
            throw std::runtime_error("production NOTES helper differs from evaluated event attribution");
        auto assisted=base,attributed=base;
        assisted[cr::detailOrder[0]]=display(correction,m.actionLoad.peak[0],m.actionLoad.work[0]);
        attributed[cr::detailOrder[0]]=display(event.reading,event.peak,event.work);
        const auto after=cr::v44::chartLamps(m,chart.judgeRank);
        std::cout<<"{\"id\":\""<<path.stem().string()<<"\",\"heads\":"<<m.heads
            <<",\"total\":"<<m.total<<",\"easy\":"<<lamps.easy<<",\"hard\":"<<lamps.hard
            <<",\"easy_after\":"<<after.easy<<",\"hard_after\":"<<after.hard
            <<",\"assist_a\":"<<correction[v::transfer::A]<<",\"assist_b\":"<<correction[v::transfer::B]
            <<",\"original_a\":"<<m.actions[0][v::transfer::A]<<",\"original_b\":"<<m.actions[0][v::transfer::B]
            <<",\"motor\":"<<v::open_n::motor(0,m.actions[0])
            <<",\"groups\":"<<event.groups<<",\"selected_groups\":"<<event.selectedGroups
            <<",\"rows\":"<<event.rows<<",\"selected_rows\":"<<event.selectedRows;
        scores("s",base);scores("assist",assisted);scores("event_candidate",attributed);
        std::cout<<"}\n";
    }
    return !std::cout.good();
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
