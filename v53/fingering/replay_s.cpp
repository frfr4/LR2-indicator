#include "model44.hpp"
#include <iostream>
#include <fstream>
#include <map>
#include <iomanip>
using namespace chart_radar;
template<size_t N> auto read(const char* path) {
    std::ifstream in(path);
    std::map<std::string,std::array<double,N>> table;
    for(std::string id;in>>id;) {
        if(table.count(id))throw std::runtime_error("duplicate "+id);
        for(auto& x:table[id])if(!(in>>x))throw std::runtime_error("bad row "+id);
    }
    if(table.size()!=2835)throw std::runtime_error("incomplete clock input");
    return table;
}
int main(int argc,char** argv) try {
    if(argc!=7)return 1;
    const auto rich=read<31>(argv[1]);
    const auto trace=read<52>(argv[2]);
    const auto hands=read<720>(argv[3]);
    const auto sequence=read<72>(argv[5]);
    const auto speeds=read<6>(argv[6]);
    const auto old=read<8>(argv[4]);
    std::cout<<std::setprecision(16);
    for(std::string id;std::cin>>id;) {
        std::array<double,297> f{};
        for(double& x:f)if(!(std::cin>>x))return 2;
        if(!rich.count(id))continue;
        const auto& r=rich.at(id);
        v44::Sections m{};
        m.duration=f[29];m.heads=f[30];m.avgDensity=f[31];
        m.total=f[34];m.normalTotal=f[35];m.poor=f[36];m.judgeRank=int(f[37]);
        size_t j=185;
        for(auto a:detailOrder)for(auto& v:m.human[a])v=f[j++];
        for(auto& v:m.gaugePath)v=f[j++];
        if(r[0]!=m.heads)return 3;
        v53::conversion::Actions u{};
        std::copy_n(r.begin()+1,u.size(),u.begin());
        if(v53::transfer::logCost(m.total)==0.) {
            const auto& measured=old.at(id);
            std::copy_n(measured.begin(),3,u.begin());
            u[5]=measured[6];
        }
        std::copy_n(r.begin()+7,m.recovery.size(),m.recovery.begin());
        const auto& load=trace.at(id);
        std::copy_n(load.begin(),8,m.actionLoad.peak.begin());
        std::copy_n(load.begin()+8,8,m.actionLoad.work.begin());
        std::copy_n(load.begin()+16,36,m.actionLoad.trace.begin());
        auto it=hands.at(id).begin();
        for(auto& view:m.hands)for(auto& moment:view)for(auto& x:moment)x=*it++;
        auto ph=sequence.at(id).begin();
        for(auto& moment:m.sequence)for(auto& x:moment)x=*ph++;
        auto z=v53::player_s::estimate(m,m.judgeRank,u);
        auto prior=v53::conversion::estimate(m,m.judgeRank,u);
        if(m.total<50.)z[0]=-1.;
        std::cout<<id<<'\t'<<z[0]<<'\t'<<z[1]<<'\t'<<prior[0]<<'\t'<<prior[1];
        Scores source{};
        for(size_t a=0;a<8;++a)source[detailOrder[a]]=old.at(id)[a];
        for(size_t a=3;a<5;++a)m.actions[a][v53::field::Gesture+2]=speeds.at(id)[a-1];
        const auto current=v53::balance::convert(source,m);
        for(auto a:detailOrder)std::cout<<'\t'<<current[a];
        for(size_t i=0;i<6;++i)std::cout<<'\t'<<v53::balance::scaled(3+i%2,speeds.at(id)[i],0.,0.);
        std::cout<<'\n';
    }
    return std::cout.good()?0:6;
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 7;}
