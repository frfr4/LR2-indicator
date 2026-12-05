#include "absorbing.hpp"
#include <chrono>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <string>
#include <unordered_map>

int main(int argc,char** argv)try {
    using namespace gaugefit_absorbing;
    if(argc<2||argc>5)throw std::invalid_argument("extract_absorbing RANKS_TSV [paths=16] [ratio=1.05] [mode_mask=3]");
    Options options;
    if(argc>2)options.paths=unsigned(std::stoul(argv[2]));
    if(argc>3)options.ratio=std::stod(argv[3]);
    if(argc>4)options.mode_mask=unsigned(std::stoul(argv[4]));
    std::unordered_map<std::string,int> ranks;
    std::ifstream rankfile(argv[1]);std::string md;int rank;
    while(rankfile>>md>>rank)if(!ranks.emplace(md,rank).second)throw std::runtime_error("duplicate rank key");
    if(!rankfile.eof()||ranks.empty())throw std::runtime_error("rank file");
    std::ios::sync_with_stdio(false);std::cin.tie(nullptr);
    std::cout<<std::setprecision(17);
    unsigned count=0;std::uint64_t headsTotal=0;Diagnostics diagnostic;
    const auto start=std::chrono::steady_clock::now();
    while(std::cin>>md) {
        double total,ignored;
        if(!(std::cin>>total))throw std::runtime_error("clock TOTAL");
        for(unsigned j=0;j<72;++j)if(!(std::cin>>ignored))throw std::runtime_error("clock prefix");
        std::size_t n;
        if(!(std::cin>>n))throw std::runtime_error("clock trace count");
        for(std::size_t i=0;i<n;++i)if(!(std::cin>>ignored>>ignored))throw std::runtime_error("clock trace");
        if(!(std::cin>>n))throw std::runtime_error("clock event count");
        std::vector<Row> rows(n);std::int64_t previous=-1;
        for(auto& r:rows) {
            std::int64_t us;
            if(!(std::cin>>us>>r.keys>>r.wheel)||us<previous||r.keys>127||r.wheel>1||(!r.keys&&!r.wheel))
                throw std::runtime_error("clock event");
            previous=us;r.time=us*1.e-6;headsTotal+=hand::count(r.keys)+unsigned(bool(r.wheel));
        }
        const auto features=measure(rows,ranks.at(md),options,&diagnostic);
        std::cout<<md;for(double x:features)std::cout<<'\t'<<x;std::cout<<'\n';std::cout.flush();++count;
    }
    if(!std::cin.eof()||!std::cout.good())throw std::runtime_error("clock IO");
    const auto elapsed=std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();
    std::cerr<<std::setprecision(10)<<"{\"charts\":"<<count<<",\"heads\":"<<headsTotal
             <<",\"seconds\":"<<elapsed<<",\"path_evaluations\":"<<diagnostic.evaluations
             <<",\"coarse_hard_reentries\":"<<diagnostic.coarseHardReentries<<"}\n";
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
