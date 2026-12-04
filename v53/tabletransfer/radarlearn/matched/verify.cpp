// 후보 추출기의 구절 선택 루프를 사용하지 않고, S 디코더의 개별 판정 노트에서 다시 합한다.
#include "model44.hpp"
#include <iomanip>
#include <iostream>
#include <sstream>

namespace cr=chart_radar;
int main() try {
    std::cout<<std::setprecision(17);
    for(std::string line;std::getline(std::cin,line);){
        std::istringstream in(line);std::string path;double a,b;
        if(!(in>>path>>a>>b))return 2;
        const auto md=std::filesystem::path(path).stem().string();
        const auto chart=cr::decodeChart(path,7,unsigned(std::stoul(md.substr(0,8),nullptr,16)));
        std::array<double,8> last;last.fill(-1e100);
        std::map<double,unsigned> keys;int before=0,after=0,wheelBefore=0,wheelAfter=0;
        unsigned holding=0,changes=0,insideScratch=0,judged=0;
        for(const auto& n:chart.notes){
            if(n.lane<0||n.lane>=8 || n.start<=last[n.lane])continue;
            ++judged;last[n.lane]=n.end;
            if(n.start<a && n.end>b)holding|=1u<<n.lane;
            if(n.end>n.start)changes+=(n.start>=a && n.start<=b)+(n.end>=a && n.end<=b);
            if(n.start>=a-.5 && n.start<a)(n.lane==7?wheelBefore:before)++;
            if(n.start>b && n.start<b+.5+1e-9)(n.lane==7?wheelAfter:after)++;
            if(n.start>=a && n.start<=b){
                if(n.lane==7)++insideScratch;else keys[n.start]|=1u<<n.lane;
            }
        }
        if(judged!=unsigned(cr::gaugeNoteCount(chart)))throw std::runtime_error("판정 수 불일치");
        std::cout<<md<<'\t'<<holding<<'\t'<<changes<<'\t'<<insideScratch<<'\t'<<before<<'\t'<<after
                 <<'\t'<<wheelBefore<<'\t'<<wheelAfter<<'\t'<<chart.total
                 <<'\t'<<(chart.total>0.?chart.total:cr::defaultGaugeTotal(judged))<<'\t'<<chart.judgeRank;
        for(auto [t,k]:keys)std::cout<<'\t'<<t<<','<<k;
        std::cout<<'\n';
    }
    return std::cin.eof()&&std::cout.good()?0:1;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
