#include "model44.hpp"
#include <iostream>
#include <fstream>
#include <map>
#include <iomanip>
using namespace chart_radar;
int main(int argc,char** argv) {
    if(argc!=2)return 1;
    std::ifstream traces(argv[1]);
    std::map<std::string,std::array<double,31>> byKey;
    for(std::string key;traces>>key;) {
        auto& row=byKey[key];
        for(auto& x:row)if(!(traces>>x))return 2;
    }
    if(byKey.size()!=2835)return 3;
    std::cout<<std::setprecision(15);
    for(std::string id;std::cin>>id;) {
        std::array<double,297> f{};
        for(double& x:f)if(!(std::cin>>x))return 4;
        auto it=byKey.find(id);
        if(it==byKey.end())continue;
        const auto& r=it->second;
        v44::Sections m{};
        m.duration=f[29];m.heads=f[30];m.avgDensity=f[31];
        m.total=f[34];m.normalTotal=f[35];m.poor=f[36];m.judgeRank=int(f[37]);
        size_t j=185;
        for(auto a:detailOrder)for(auto& v:m.human[a])v=f[j++];
        for(auto& v:m.gaugePath)v=f[j++];
        if(r[0]!=m.heads)return 5;
        v53::conversion::Actions u{};
        std::copy_n(r.begin()+1,u.size(),u.begin());
        std::copy_n(r.begin()+7,m.recovery.size(),m.recovery.begin());
        auto z=v53::conversion::estimate(m,m.judgeRank,u);
        if(m.total<50.)z[0]=-1.;
        std::cout<<id<<'\t'<<z[0]<<'\t'<<z[1]<<'\n';
    }
    return std::cout.good()?0:6;
}
