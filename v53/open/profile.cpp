// Original 120 physical readings. No chart names or score inputs.
#include "model44.hpp"
#include <iomanip>
#include <iostream>
using namespace chart_radar;
using namespace chart_radar::v53;
int main() {
    std::ios::sync_with_stdio(false);std::cin.tie(nullptr);
    std::cout<<std::setprecision(16);
    struct Event {double t;unsigned keys;};
    size_t n;
    while(std::cin>>n) {
        std::vector<Event> keys(n);
        for(auto& row:keys) {
            long long us;
            if(!(std::cin>>us>>row.keys))return 2;
            row.t=us*1.e-6;
        }
        articulation::Observations obs{};
        for(size_t j=0;j<24;++j)if(!(std::cin>>obs[0][together::Pressure+j]))return 3;
        const auto profile=articulation::keyboard(obs,keys);
        std::cout<<articulation::physicalUnit(profile);
        for(auto v:profile)std::cout<<' '<<v;
        std::cout<<'\n';
    }
    return std::cin.eof()?0:1;
}
