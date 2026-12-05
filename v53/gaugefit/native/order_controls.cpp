// Reverse simultaneous heads without changing any head's demand or shock.
#include "model44.hpp"
#include "../history/absorbing.hpp"
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <string>
#include <unordered_map>

namespace a=gaugefit_absorbing;
namespace cr=chart_radar;

template<class T> void array(const T& values) {
    std::cout<<'[';bool first=true;
    for(const auto& x:values){if(!first)std::cout<<',';first=false;std::cout<<x;}
    std::cout<<']';
}

void orderCheck(const std::string& id,const std::vector<a::Row>& rows,int rank,const a::Options& options) {
    unsigned n=0,multi=0;std::vector<std::size_t> offsets{0};
    for(const auto& r:rows){const auto width=a::hand::count(r.keys)+unsigned(bool(r.wheel));
        n+=width;multi+=width>1;offsets.push_back(n);}
    const auto nodes=a::shocks(options.paths);
    const double gain=1.2*cr::defaultGaugeTotal(n)/n;
    a::Raw original{},reversed{};
    std::array<std::array<unsigned,2>,2> changed{},raised{};
    std::array<std::array<double,2>,2> maximum{},difference{};
    a::Diagnostics diagnostics;
    for(unsigned order=0;order<6;++order)for(unsigned device=0;device<2;++device) {
        const auto loads=ending_study::measure(rows,a::hand::Map(a::hand::orders[order],bool(device)),bool(device));
        const auto events=a::heads(rows,loads);
        if(events.size()!=n)throw std::runtime_error("head count changed");
        const auto context=a::contexts(events,nodes);
        for(unsigned mode=0;mode<2;++mode) {
            std::array<std::vector<double>,2> p,q;
            for(unsigned sample=0;sample<options.paths;++sample) {
                auto path=a::thresholds(events,context,sample,mode==1,rank);
                const auto first=a::requirement(path,gain,options,&diagnostics);
                for(std::size_t i=0;i<rows.size();++i)
                    std::reverse(path.begin()+offsets[i],path.begin()+offsets[i+1]);
                const auto second=a::requirement(path,gain,options,&diagnostics);
                for(unsigned gauge=0;gauge<2;++gauge) {
                    p[gauge].push_back(first[gauge]);q[gauge].push_back(second[gauge]);
                    const double delta=second[gauge]-first[gauge];
                    changed[mode][gauge]+=std::abs(delta)>1.e-10;
                    raised[mode][gauge]+=delta>1.e-10;
                    maximum[mode][gauge]=std::max(maximum[mode][gauge],std::abs(delta));
                    difference[mode][gauge]+=delta;
                }
            }
            for(unsigned gauge=0;gauge<2;++gauge) {
                const auto first=a::summary(p[gauge]),second=a::summary(q[gauge]);
                for(unsigned stat=0;stat<3;++stat) {
                    original[a::index(mode,order,device,gauge,stat)]=first[stat];
                    reversed[a::index(mode,order,device,gauge,stat)]=second[stat];
                }
            }
        }
    }
    std::cout<<"{\"chart\":\""<<id<<"\",\"heads\":"<<n<<",\"rows\":"<<rows.size()
             <<",\"simultaneous_rows\":"<<multi<<",\"paths_per_mode_gauge\":"<<12*options.paths
             <<",\"path_evaluations\":"<<diagnostics.evaluations
             <<",\"observed_hard_reentries\":"<<diagnostics.coarseHardReentries<<",\"comparisons\":[";
    for(unsigned mode=0;mode<2;++mode)for(unsigned gauge=0;gauge<2;++gauge) {
        if(mode||gauge)std::cout<<',';
        std::cout<<"{\"mode\":"<<mode<<",\"gauge\":"<<gauge
                 <<",\"changed\":"<<changed[mode][gauge]<<",\"raised\":"<<raised[mode][gauge]
                 <<",\"max_absolute_change\":"<<maximum[mode][gauge]
                 <<",\"sum_signed_change\":"<<difference[mode][gauge]<<'}';
    }
    std::cout<<"],\"raw_original\":";array(original);
    std::cout<<",\"raw_reversed\":";array(reversed);std::cout<<"}\n";
}

void originalCheck(const std::filesystem::path& path) {
    cr::RadarTempo tempo;
    const auto chart=cr::decodeChart(path,7,0,&tempo);
    double bpm=0.;const auto frames=cr::v37::timeline(chart,tempo,bpm);
    std::vector<a::Row> rows;
    for(const auto& frame:frames)if((frame.keys&127u)||frame.scratch)
        rows.push_back({std::nearbyint(frame.t*1.e6)*1.e-6,unsigned(frame.keys)&127u,unsigned(bool(frame.scratch))});
    std::uint64_t checked=0;
    for(unsigned order=0;order<6;++order)for(unsigned device=0;device<2;++device) {
        const std::string digits=a::hand::orders[order];
        auto moved=rows;
        for(auto& row:moved){unsigned keys=0;
            for(unsigned lane=0;lane<7;++lane)if(row.keys&(1u<<lane))
                keys|=1u<<digits.find(char('1'+lane));row.keys=keys;}
        const auto expected=ending_study::measure(rows,a::hand::Map(digits.c_str(),bool(device)),bool(device));
        const auto actual=ending_study::measure(moved,a::hand::Map("1234567",bool(device)),bool(device));
        if(expected.size()!=actual.size())throw std::runtime_error("row count");
        for(std::size_t i=0;i<actual.size();++i)for(unsigned side=0;side<2;++side) {
            if(expected[i].notes[side]!=actual[i].notes[side] || expected[i].work[side]!=actual[i].work[side])
                throw std::runtime_error("physical layout changes hand load");
            ++checked;
        }
    }
    a::Diagnostics diagnostic;
    const auto raw=a::measure(rows,chart.judgeRank,{},&diagnostic);
    std::cout<<"{\"chart\":\""<<path.stem().string()<<"\",\"rows\":"<<rows.size()
             <<",\"layout_device_conditions\":12,\"hand_rows_exact\":"<<checked
             <<",\"rank\":"<<chart.judgeRank<<",\"raw\":";array(raw);std::cout<<"}\n";
}

int main(int argc,char** argv)try {
    std::cout<<std::setprecision(17);
    if(argc<2)throw std::invalid_argument("order_controls RANKS_TSV < CLOCKS, or --originals CHART...");
    if(std::string(argv[1])=="--originals") {
        if(argc<3)throw std::invalid_argument("missing originals");
        for(int i=2;i<argc;++i)originalCheck(argv[i]);return 0;
    }
    a::Options options;
    std::ifstream rankfile(argv[1]);std::unordered_map<std::string,int> ranks;std::string id;int rank;
    while(rankfile>>id>>rank)if(!ranks.emplace(id,rank).second)throw std::runtime_error("duplicate rank");
    if(!rankfile.eof()||ranks.empty())throw std::runtime_error("rank input");
    while(std::cin>>id) {
        double ignored;if(!(std::cin>>ignored))throw std::runtime_error("TOTAL");
        for(unsigned j=0;j<72;++j)if(!(std::cin>>ignored))throw std::runtime_error("prefix");
        std::size_t n;if(!(std::cin>>n))throw std::runtime_error("trace count");
        for(std::size_t i=0;i<n;++i)if(!(std::cin>>ignored>>ignored))throw std::runtime_error("trace");
        if(!(std::cin>>n))throw std::runtime_error("event count");std::vector<a::Row> rows(n);
        std::int64_t previous=-1;
        for(auto& row:rows){std::int64_t time;
            if(!(std::cin>>time>>row.keys>>row.wheel)||time<previous||row.keys>127||row.wheel>1||(!row.keys&&!row.wheel))
                throw std::runtime_error("event");previous=time;row.time=time*1.e-6;}
        orderCheck(id,rows,ranks.at(id),options);std::cout.flush();
    }
    if(!std::cin.eof()||!std::cout.good())throw std::runtime_error("IO");
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
