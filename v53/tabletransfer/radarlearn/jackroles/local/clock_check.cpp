// 각 차분의 재생 속도를 바꿔 얻은 S의 실제 double 형상 시계가 비트값까지 같은지 확인한다.
#include "model44.hpp"
#include <cstring>
#include <iomanip>
#include <iostream>
using namespace chart_radar;
namespace t=v53::tempo_q;
int main() try {
    for(std::string line;std::getline(std::cin,line);) {
        const auto tab=line.find('\t');
        if(tab==line.npos)return 2;
        const auto md=line.substr(0,tab);
        RadarTempo tempo;
        const auto chart=decodeChart(line.substr(tab+1),7,unsigned(std::stoul(md.substr(0,8),nullptr,16)),&tempo);
        const auto raw=t::source(v53::independent::keyboard(chart,tempo));
        std::cout<<md;
        t::Clock last(raw);
        for(const double speed:{.98,1.,1.02}) {
            auto rows=raw;
            for(auto& row:rows)row.t/=speed;
            t::Clock current(rows);
            if(speed!=.98) {
                if(!(current.logRate>last.logRate) || current.shape.size()!=last.shape.size())
                    throw std::runtime_error("속도·형상 행 수 불일치");
                unsigned diff=0,differentTicks=0;
                std::vector<double> stretches{std::exp(-t::origin)};
                for(int i=0;t::origin+i*t::step<last.logRate;++i)
                    stretches.push_back(std::exp(-(t::origin+(i+1)*t::step)));
                for(size_t i=0;i<current.shape.size();++i) {
                    auto& x=current.shape[i];auto& y=last.shape[i];
                    if(x.keys!=y.keys)throw std::runtime_error("건반 행 불일치");
                    if(std::memcmp(&x.t,&y.t,sizeof(double))!=0) {
                        ++diff;
                        for(const double stretch:stretches)
                            differentTicks+=std::nearbyint((x.t*stretch)*1.e6)!=std::nearbyint((y.t*stretch)*1.e6);
                    }
                }
                std::cout<<'\t'<<diff<<'\t'<<differentTicks;
            }
            last=std::move(current);
        }
        std::cout<<'\n';
    }
    return std::cin.eof()?0:2;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 3;}
