// Reprice the original observations without a second BMS download.
#include "model44.hpp"
#include <iostream>
#include <iomanip>
using namespace chart_radar;
using namespace chart_radar::v53;
int main() {
    std::ios::sync_with_stdio(false);std::cin.tie(nullptr);
    std::cout<<std::fixed<<std::setprecision(2);
    double debt,dose,energy;
    while(std::cin>>debt>>dose>>energy) {
        v46::ScrollContext context{};
        for(double& v:context)if(!(std::cin>>v))return 2;
        if(std::abs(v46::visualEnergy(context)-energy)>1.e-8)return 3;
        field::Observations x{};
        for(auto& row:x)for(double& v:row)if(!(std::cin>>v))return 4;
        articulation::Profile profile{};
        for(double& v:profile)if(!(std::cin>>v))return 5;
        const double unit=open_n::physicalUnit(profile);
        for(auto& row:x)row[field::Unit]=unit;
        const auto z=open_n::score(x);
        for(size_t a=0;a<5;++a)std::cout<<z[a]<<' ';
        std::cout<<open_n::endurance(debt)<<' '<<z[5]<<' '<<open_n::reading(dose,energy)<<'\n';
    }
    return std::cin.eof()?0:6;
}
