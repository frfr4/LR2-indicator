#include "model44.hpp"
#include <load_r.hpp>
#include <iostream>
#include <iomanip>
using namespace chart_radar;
using namespace chart_radar::v53;
template<class Rows>
void emit(const std::string& md,const Rows& keys,const Motion& hand,const Rows& full,double total) {
    int heads=0;
    for(const auto& r:full)heads+=balance::width(r.keys)+int(r.scratch);
    const auto load=balance::measure(keys,full,defaultGaugeTotal(heads));
    std::cout<<md;
    for(auto v:load.peak)std::cout<<'\t'<<v;
    for(auto v:load.work)std::cout<<'\t'<<v;
    for(auto v:load.trace)std::cout<<'\t'<<v;
    std::cout<<'\n';

}
int main(int argc,char** argv) try {
    std::cout<<std::setprecision(15);
    std::ios::sync_with_stdio(false);std::cin.tie(nullptr);
    struct Event { double t; unsigned keys, scratch; };
    for(std::string md;std::cin>>md;) {
        double total;
        if(!(std::cin>>total))return 1;
        Motion hand{};
        for(auto& channel:hand.signal)for(auto& v:channel)if(!(std::cin>>v))return 1;
        size_t n;
        if(!(std::cin>>n))return 1;
        std::vector<Event> rows(n);
        for(auto& row:rows) {
            int64_t us;
            if(!(std::cin>>us>>row.keys))return 1;
            row.t=us*1.e-6;
        }
        if(!(std::cin>>n))return 1;
        std::vector<Event> full(n);
        for(auto& row:full) {
            int64_t us;
            if(!(std::cin>>us>>row.keys>>row.scratch))return 1;
            row.t=us*1.e-6;
        }
        emit(md,rows,hand,full,total);
    }
    return std::cin.eof() && std::cout.good()?0:2;
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n';return 3; }
