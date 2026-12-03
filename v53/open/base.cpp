#include "model44.hpp"
#include <iomanip>
#include <iostream>
using namespace chart_radar::v53;
int main() {
    std::ios::sync_with_stdio(false);std::cin.tie(nullptr);
    std::cout<<std::setprecision(17);
    double ignored;
    while(std::cin>>ignored) {
        for(int i=1;i<23;++i)if(!(std::cin>>ignored))return 2;
        for(size_t a=0;a<6;++a) {
            field::Reading x{};
            for(double& v:x)if(!(std::cin>>v))return 3;
            std::cout<<open_n::unscaled(a,x)<<' ';
        }
        std::cout<<'\n';
    }
    return std::cin.eof()?0:1;
}
