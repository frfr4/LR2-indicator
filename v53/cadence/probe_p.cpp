// Validate the installed O actions on clocks. Compare only the five
// keyboard axes for speed changes because the archive lacks hold tails.
#include "model44.hpp"
#include "span.hpp"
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
    const auto rows=transfer::gestures(keys,true);
    cadence::Hands h(rows);
    auto read=returns_o::observe(keys,hand,full,total);
    auto emit=[&](double x){std::cout<<'\t'<<x;};
    for(size_t i=0;i<24;++i)emit(read[independent::Flow][together::Pressure+i]);
    for(size_t i=0;i<18;++i)emit(read[independent::Deck][i]);
    for(auto& x:h.demand)emit(x.maximum().rate);
    auto deck=cadence::platter(full,0.);
    for(size_t i=0;i<6;++i)emit(deck[i]);
    auto peak=h.demand[0].maximum();
    emit(h.cycle>0.?15.*h.returns/h.cycle:0.);
    emit(h.returns?h.crowding/h.returns:0.);
    emit(h.returns?h.overlap/h.returns:0.);
    emit(peak.end-peak.start);
    emit(h.single.maximum().rate);
    emit(h.pair.maximum().rate);
    for(auto& x:h.demand)emit(x.work());
    for(size_t i=6;i<11;++i)emit(deck[i]);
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
