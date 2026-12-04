// 한 번 고정한 S 키 시계에서 배속마다 새 동작 비용을 직접 재관측한다.
#include "returns.hpp"
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>

namespace r=return_study;
int main(int argc,char** argv) try {
    if(argc!=3)throw std::runtime_error("coefficients + speed mode");
    std::ifstream wfile(argv[1]);r::Weights w{};
    for(double& v:w)if(!(wfile>>v) || v<0. || !std::isfinite(v))throw std::runtime_error("계수 오류");
    const bool historical=std::string(argv[2])=="synthetic";
    std::vector<double> rates=historical?std::vector<double>{.5,100./150.,125./150.,1.,175./150.,200./150.,240./150.}:std::vector<double>{.98,1.,1.02};
    std::cout<<std::setprecision(17);
    for(std::string line;std::getline(std::cin,line);) {
        std::istringstream in(line);
        std::string name;in>>name;
        const std::filesystem::path path(name);
        const auto key=path.stem().string();
        r::cr::RadarTempo timing;
        const auto chart=r::cr::decodeChart(path,7,historical?0:std::stoul(key.substr(0,8),nullptr,16),&timing);
        const auto bare=r::tq::source(r::cr::v53::independent::keyboard(chart,timing));
        double maxResidual=0.;
        std::cout<<key;
        for(std::string order:r::cr::v53::fingering::orders) {
            const auto normal=r::features(bare,order);
            for(double rate:rates) {
                auto timed=bare;
                for(auto& row:timed)row.t/=rate;
                const auto direct=r::features(timed,order);
                for(size_t i=0;i<normal.size();++i){
                    const double analytic=normal[i]*std::pow(rate,i%2?1.65:1.);
                    maxResidual=std::max(maxResidual,std::abs(direct[i]-analytic)/(1.+analytic));
                }
                double base=-1.;
                if(!historical && !(in>>base))throw std::runtime_error("S 상위 시계 개수 불일치");
                if(base<0.) {
                    for(auto& e:timed) {
                        unsigned mask=0;
                        for(unsigned pos=0;pos<7;++pos)if(e.keys&(1u<<(order[pos]-'1')))mask|=1u<<pos;
                        e.keys=mask;
                    }
                    base=r::cr::v53::balance::scaled(3,r::tq::measure(timed,chart.total)[0],0.,0.);
                }
                const double value=r::predict(base,direct,w);
                if(!std::isfinite(value))throw std::runtime_error("유한하지 않은 예측");
                std::cout<<'\t'<<value;
            }
        }
        std::cout<<'\t'<<maxResidual<<'\n';
    }
    return std::cin.eof() && std::cout.good()?0:2;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
