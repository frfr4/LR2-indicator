// 동결 TECH 계수를 C++에서 적용한다. 입력은 제품 S 및 실제 타건에서 계산한 교대 비용이다.
#include <cmath>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

int main(int argc,char** argv) {
    if(argc<2) return 1;
    std::vector<double> price;
    for (int i=1;i<argc;++i) {
        const double value=std::stod(argv[i]);
        if(!std::isfinite(value)||value<0.) return 2;
        price.push_back(value);
    }
    std::cout<<std::setprecision(17);
    for (std::string line;std::getline(std::cin,line);) {
        std::istringstream data(line);
        std::string id;
        if(!(data>>id)) return 3;
        double result=0.;
        for (auto w:price) {
            double value;
            if(!(data>>value)||!std::isfinite(value)||value<0.) return 4;
            result+=w*value;
        }
        std::string extra;
        if(data>>extra || !std::isfinite(result)) return 5;
        std::cout<<id<<'\t'<<result<<'\n';
    }
    return std::cin.eof()&&std::cout.good()?0:1;
}
