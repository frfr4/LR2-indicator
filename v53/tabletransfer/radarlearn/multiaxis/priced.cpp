#include "../../../identifiability/events/events.hpp"
#include "motion.hpp"
#include <iomanip>
#include <iostream>

namespace cr=chart_radar;
namespace m=cr::v53::multiaxis;
using Scores=std::array<double,8>;
struct Model {
    double power;
    std::array<std::array<double,4>,5> coef;
    Scores price(Scores s,const m::Work& w) const {
        for (size_t a=0;a<5;++a) {
            s[a]*=coef[a][0];
            for (size_t j=0;j<3;++j) s[a]+=coef[a][1+j]*std::pow(w[a*3+j],power);
        }
        return s;
    }
};

int main(int argc,char** argv) try {
    if(argc!=2) return 1;
    Model model;
    if(!(std::cin>>model.power) || !(model.power>0)) return 2;
    for(auto& axis:model.coef) for(auto& v:axis) if(!(std::cin>>v)||v<0.) return 2;
    std::cout<<std::setprecision(17);
    std::string id;
    if(std::string(argv[1])=="matrix") {
        while(std::cin>>id) {
            Scores s; m::Work w;
            for(auto& v:s) if(!(std::cin>>v)) return 3;
            for(auto& v:w) if(!(std::cin>>v)) return 3;
            std::cout<<id;
            for(double x:model.price(s,w)) std::cout<<'\t'<<x;
            std::cout<<'\n';
        }
    } else if(std::string(argv[1])=="bms") {
        while(std::cin>>id) {
            const std::filesystem::path path(id);
            const auto name=path.stem().string();
            cr::RadarTempo tempo;
            auto chart=cr::decodeChart(path,7,cr::event_sidecar::catalogSeed(name),&tempo);
            const auto sections=cr::v44::measure(chart,tempo);
            const auto old=cr::v44::scores(sections);
            Scores s;
            for(size_t a=0;a<s.size();++a) s[a]=old[cr::detailOrder[a]];
            for(size_t a:{3,4}) s[a]=cr::v53::balance::scaled(a,sections.actions[a][cr::v53::field::Gesture+2],0.,0.);
            std::vector<m::Row> rows;
            for(const auto& row:cr::v53::tempo_q::source(cr::v53::independent::keyboard(chart,tempo))) {
                if(!rows.empty()&&row.t==rows.back().t) rows.back().keys|=row.keys;
                else rows.push_back({row.t,row.keys});
            }
            auto w=m::measure(rows);
            std::cout<<name;
            for(double x:model.price(s,w)) std::cout<<'\t'<<x;
            for(double x:w) std::cout<<'\t'<<x;
            std::cout<<'\n';
        }
    } else return 1;
    return std::cin.eof()&&std::cout.good()?0:4;
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n'; return 5;}
