// 같은 실제 원본을 여섯 배치로 재배열하고 각 배치의 시계를 직접 세 배속으로 다시 읽는다.
#include "../read.hpp"
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>

namespace jr=chart_radar::v53::jackruns;
namespace f=chart_radar::v53::fingering;

int main(int argc,char** argv) try {
    if(argc!=2)throw std::runtime_error("동결한 계수 TSV 필요");
    std::ifstream weights(argv[1]);
    std::string line;
    if(!std::getline(weights,line)||line!="feature\tweight")throw std::runtime_error("계수 표 헤더 오류");
    const auto names=jr::names();
    std::vector<std::pair<size_t,double>> prices;
    double native=-1.;
    while(std::getline(weights,line)) {
        const auto tab=line.find('\t');
        const auto field=line.substr(0,tab);
        const double w=std::stod(line.substr(tab+1));
        if(!std::isfinite(w)||w<0.)throw std::runtime_error("음수 또는 비유한 동결 가격");
        if(field=="S_JACK_RAW"){native=w;continue;}
        const auto it=std::find(names.begin(),names.end(),field);
        if(it==names.end())throw std::runtime_error("추출기·동결 계수 스키마가 다름");
        prices.emplace_back(it-names.begin(),w);
    }
    if(native<0.||prices.size()!=20)throw std::runtime_error("동결 가격 누락");
    std::cout<<std::setprecision(17);
    while(std::getline(std::cin,line)) {
        const auto tab=line.find('\t');
        const std::filesystem::path file=line.substr(0,tab);
        std::istringstream clocks(line.substr(tab+1));
        const auto original=jr::read(file);
        std::cout<<file.stem().string();
        double maxRelative=0.,maxPriceDelta=0.;
        unsigned changed=0;
        for(const auto order:f::orders) {
            const auto physical=jr::reorder(original,order);
            const auto center=jr::measure(physical);
            for(const double speed:{.98,1.,1.02}) {
                double s;
                if(!(clocks>>s)||!std::isfinite(s))throw std::runtime_error("S 원시값 누락");
                jr::Report live=center;
                if(speed!=1.) {
                    auto fast=physical;
                    for(auto& row:fast)row.t/=speed;
                    live=jr::measure(fast);
                    for(size_t j=0;j<center.groups.size();++j) {
                        const auto& a=live.groups[j];const auto& b=center.groups[j];
                        if(a.runs!=b.runs||a.hits!=b.hits||a.intervals!=b.intervals)++changed;
                    }
                }
                const auto direct=jr::columns(live);
                const auto expected=jr::columns(center,speed);
                double value=native*s,analytic=native*s;
                for(const auto& [idx,w]:prices) {
                    value+=w*direct[idx];
                    analytic+=w*expected[idx];
                    maxRelative=std::max(maxRelative,std::abs(direct[idx]-expected[idx])/(1.+expected[idx]));
                }
                maxPriceDelta=std::max(maxPriceDelta,std::abs(analytic-value));
                if(!std::isfinite(value))throw std::runtime_error("비유한 JACK");
                std::cout<<'\t'<<value;
            }
        }
        std::cout<<'\t'<<changed<<'\t'<<maxRelative<<'\t'<<maxPriceDelta<<'\n';
    }
    return !std::cin.eof()||!std::cout.good();
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
