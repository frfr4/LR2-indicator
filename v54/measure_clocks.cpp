// Replay the two changed display axes on checksum-pinned original onset clocks.
// This tool does not reconstruct missing hold tails or change any lamp inputs.
#include "model44.hpp"
#include <iomanip>
#include <iostream>

namespace cr=chart_radar;
namespace v=cr::v53;

struct Row {double t=0.;unsigned keys=0,scratch=0;};

int main() try {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    std::cout<<std::setprecision(17);
    for(std::string md;std::cin>>md;) {
        double total;
        if(!(std::cin>>total))return 2;
        v::Motion hand{};
        for(auto& channel:hand.signal)for(auto& value:channel)
            if(!(std::cin>>value))return 2;
        size_t n;
        if(!(std::cin>>n))return 2;
        std::vector<Row> keys(n);
        for(auto& row:keys) {
            int64_t us;
            if(!(std::cin>>us>>row.keys))return 2;
            row.t=us*1.e-6;
        }
        if(!(std::cin>>n))return 2;
        std::vector<Row> full(n);
        double heads=0.;
        for(auto& row:full) {
            int64_t us;
            if(!(std::cin>>us>>row.keys>>row.scratch))return 2;
            row.t=us*1.e-6;
            heads+=v::countKeys(row.keys&127u)+int(bool(row.scratch));
        }
        if(md.size()!=32 || keys.empty() || full.empty())return 3;
        const auto actions=v::returns_o::observe(keys,hand,full,total);
        const auto load=v::balance::measure(v::tempo_q::source(keys),full,cr::defaultGaugeTotal(heads));
        auto reading=actions[v::independent::Flow];
        double peak=load.peak[0],work=load.work[0];
#ifdef V54_RUNTIME
        const auto display=cr::v54::notes::measure(keys,reading,peak,work);
        reading=display.reading;peak=display.peak;work=display.work;
#endif
        const double notes=v::balance::scaled(0,v::returns_o::points(v::independent::Flow,reading),peak,work);
        const double jack=v::balance::scaled(3,actions[3][v::field::Gesture+2],0.,0.);
        if(!std::isfinite(notes)||!std::isfinite(jack)||notes<0.||jack<0.)return 4;
        std::cout<<md<<'\t'<<notes<<'\t'<<std::round(notes*100.)/100.
                 <<'\t'<<jack<<'\t'<<std::round(jack*100.)/100.<<'\n';
    }
    return std::cin.eof() && std::cout.good()?0:5;
} catch(const std::exception& e) {
    std::cerr<<e.what()<<'\n';return 1;
}
