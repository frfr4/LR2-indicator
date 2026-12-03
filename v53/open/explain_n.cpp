// Explain the N winner without changing the shipped scoring paths.
#include "model44.hpp"
#include <iomanip>
#include <iostream>
using namespace chart_radar::v53;
int main() {
    std::ios::sync_with_stdio(false);std::cin.tie(nullptr);
    std::cout<<std::setprecision(16);
    double ignored;
    while(std::cin>>ignored) {
        for(int i=1;i<23;++i)if(!(std::cin>>ignored))return 2;
        field::Observations rows{};
        for(auto& row:rows)for(double& v:row)if(!(std::cin>>v))return 3;
        articulation::Profile profile{};
        for(double& v:profile)if(!(std::cin>>v))return 4;
        using namespace open_n;
        const double factor=physicalUnit(profile);
        for(size_t a=0;a<6;++a) {
            auto& x=rows[a];x[Unit]=factor;
            const double raw=motor(a,x),base=specific(a,x,motorMap(raw));
            const double p=a==Deck?base:pressure(x);
            const double r=range_m::rate(a,x);
            const double ratio=std::sqrt(raw/ref::motor*p/(a==Deck?ref::wrist:ref::pressure));
            const double risk=std::exp(transfer::headerSlope*x[Risk]);
            const double load=ref::points*std::pow(ratio,1.65)*risk;
            const double repeat=ref::points*std::sqrt(.5*r)*upper::ramp((r-.55)/.90)*risk;
            const double fit=core(a,x,base,p);
            if(cents(factor*std::max({fit,load,repeat}))!=points(a,x))return 5;
            for(auto v:{factor,raw,p,fit*factor,load*factor,repeat*factor,points(a,x)})
                std::cout<<v<<' ';
        }
        std::cout<<'\n';
    }
    return std::cin.eof()?0:6;
}
