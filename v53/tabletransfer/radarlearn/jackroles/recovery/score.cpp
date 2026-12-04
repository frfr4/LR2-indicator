#include <array>
#include <iomanip>
#include <iostream>
int main() {
    std::array<std::array<double,3>,3> price{};
    for(auto& role:price)for(auto& k:role)if(!(std::cin>>k))return 1;
    std::cout<<std::setprecision(17);
    double first;
    while(std::cin>>first) {
        std::array<double,3> base{first};
        if(!(std::cin>>base[1]>>base[2]))return 2;
        for(unsigned role=0;role<3;++role) {
            double extra=0.;
            for(unsigned t=0;t<3;++t){double x;if(!(std::cin>>x))return 2;extra+=price[role][t]*x;}
            std::cout<<(role?"\t":"")<<(base[role]+extra);
        }
        std::cout<<'\n';
    }
    return std::cin.eof()&&std::cout.good()?0:3;
}
