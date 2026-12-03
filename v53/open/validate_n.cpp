// Validate the installed M and N actions on clocks. Compare only the five
// keyboard axes for speed changes because the archive lacks hold tails.
#include "model44.hpp"
#include <iostream>
#include <iomanip>
using namespace chart_radar;
using namespace chart_radar::v53;
unsigned flip(unsigned k) {
    unsigned out=0;
    for(int i=0;i<7;++i)if(k&(1u<<i))out|=1u<<(6-i);
    return out;
}
template<class Rows>
void emit(const std::string& md,const Rows& keys,const Motion& hand,const Rows& full,double total) {
    std::cout<<md;
    for(int pass:{0,1,2,3,4}) {
        auto k=keys,all=full;
        Motion m=hand;
        if(pass==1)for(auto* v:{&k,&all})for(auto& f:*v)f.keys=flip(f.keys);
        if(pass==2){m={};all=k;}
        if(pass>=3)for(auto* v:{&k,&all})for(auto& f:*v)f.t/=(pass==3?.98:1.02);
        const auto obs=open_n::observe(k,m,all,total);
        for(auto v:open_n::score(obs))std::cout<<'\t'<<v;
    }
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
