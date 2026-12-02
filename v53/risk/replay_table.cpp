#include <patternC.hpp>
#include <iomanip>
#include <iostream>
int main() {
    using namespace chart_radar::v53;
    std::cout<<std::fixed<<std::setprecision(2);
    for(std::string key;std::cin>>key;) {
        study::Axes base{};std::array<double,365> m{};
        for(double& v:base)if(!(std::cin>>v))return 1;
        for(double& v:m)if(!(std::cin>>v))return 1;
        const auto rate=[&](int ch){int i=21+6*ch;return study::sustainedRate(m[i+1],m[i+3],m[i+2]);};
        const study::Evidence e{rate(0),rate(4),rate(3),rate(6),rate(7),rate(9),rate(11),
            .50*m[107]+.35*m[110]+.15*m[108],m[116],m[105],m[10],m[16],m[17],m[20],
            rate(2),rate(1),rate(5),rate(8)};
        const auto scores=risk::classify(study::attribute(base,e),e);
        std::cout<<key;for(double v:scores)std::cout<<'\t'<<v;std::cout<<'\n';
    }
    return std::cin.eof()&&std::cout.good()?0:2;
}
