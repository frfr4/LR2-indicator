// 독립 원본으로 S 일곱 축과 동결된 재입력 JACK을 함께 측정한다.
#include "returns.hpp"
#include <fstream>
#include <iomanip>
#include <iostream>
namespace r=return_study;
int main(int argc,char** argv) try {
    if(argc!=2)throw std::runtime_error("계수 경로 필요");
    std::ifstream f(argv[1]);r::Weights weights{};
    for(auto& v:weights)if(!(f>>v)||!std::isfinite(v)||v<0.)throw std::runtime_error("동결 계수 오류");
    std::cout<<std::setprecision(17)<<"md5\tNOTES\tTECH\tDELAY\tJACK\tCHORD\tSTAMINA\tSCRATCH\tSOF-LAN\n";
    for(std::string file;std::getline(std::cin,file);){
        const std::filesystem::path path(file);
        const auto id=path.stem().string();
        r::cr::RadarTempo t;
        const auto c=r::cr::decodeChart(path,7,std::stoul(id.substr(0,8),nullptr,16),&t);
        if(c.notes.empty())throw std::runtime_error("7키 판정 입력 없음");
        const auto s=r::cr::v44::measure(c,t);
        const auto axis=r::cr::v44::scores(s);
        const auto bare=r::tq::source(r::cr::v53::independent::keyboard(c,t));
        const double base=r::cr::v53::balance::scaled(3,s.actions[3][r::cr::v53::field::Gesture+2],0.,0.);
        if(std::round(base*100.)/100.!=axis[r::cr::detailOrder[3]])throw std::runtime_error("제품 JACK 표시 불일치");
        const double jack=r::predict(base,r::features(bare,"1234567"),weights);
        std::cout<<id;
        for(size_t j=0;j<8;++j)std::cout<<'\t'<<(j==3?jack:axis[r::cr::detailOrder[j]]);
        std::cout<<'\n';
    }
    return std::cin.eof()&&std::cout.good()?0:1;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
