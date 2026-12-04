// file <MD5.bms> <새 S 계산 여부> 또는 shape <이름> <시간,마스크 공백 목록>.
// stdin 모드별 원시 결과는 연구 private 폴더에서만 보존한다.
#include "returns.hpp"
#include <iomanip>
#include <iostream>
#include <sstream>
namespace r=return_study;
int main() try {
    std::cout<<std::setprecision(17);
    for(std::string line;std::getline(std::cin,line);) {
        std::istringstream cmd(line);
        std::string mode,id,path;cmd>>mode>>id;
        r::Rows rows;
        double total=300.;int need=0;
        if(mode=="file"){
            std::filesystem::path p(id);id=p.stem().string();cmd>>need;
            r::cr::RadarTempo timing;
            const auto c=r::cr::decodeChart(p,7,std::stoul(id.substr(0,8),nullptr,16),&timing);
            total=c.total;rows=r::tq::source(r::cr::v53::independent::keyboard(c,timing));
        } else if(mode=="shape"){
            need=1;
            double t;unsigned m;
            while(cmd>>t>>m){if(m&127u)rows.push_back({t,m&127u});}
        } else throw std::runtime_error("입력 형식 오류");
        for(const std::string order:r::cr::v53::fingering::orders) {
            const auto x=r::features(rows,order);
            double base=-1.;
            if(need && (mode=="shape" || order=="1234567")) {
                auto moved=rows;
                for(auto& hit:moved){
                    unsigned mask=0;
                    for(unsigned pos=0;pos<7;++pos)if(hit.keys&(1u<<(order[pos]-'1')))mask|=(1u<<pos);
                    hit.keys=mask;
                }
                base=r::cr::v53::balance::scaled(3,r::tq::measure(moved,total)[0],0.,0.);
            }
            std::cout<<id<<'\t'<<order<<'\t'<<base;
            for(double f:x)std::cout<<'\t'<<f;
            std::cout<<'\n';
        }
    }
    return std::cin.eof()&&std::cout.good()?0:2;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
