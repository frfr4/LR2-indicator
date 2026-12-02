#include "model44.hpp"
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <set>
using namespace chart_radar;
using Event=std::tuple<long long,int,long long>;
using Hits=std::set<Event>;
Hits read(const char* hash){
    RadarTempo timing;
    auto c=decodeChart(std::filesystem::path("inputs")/(std::string(hash)+".bms"),7,unsigned(std::stoul(std::string(hash).substr(0,8),nullptr,16)),&timing);
    Hits hit;std::array<double,8> held;held.fill(-1.e12);
    for(auto& n:c.notes)if(n.lane>=0 && n.lane<8 && n.start>held[n.lane]){
        hit.emplace(std::llround(n.start*1e6),n.lane,std::llround(n.end*1e6));held[n.lane]=n.end;
    }
    std::cout<<"META "<<hash<<" "<<hit.size()<<" rank "<<c.judgeRank<<" total "<<c.total<<" first "<<std::get<0>(*hit.begin())/1e6<<" last "<<std::get<0>(*hit.rbegin())/1e6<<"\n";
    return hit;
}
int main(){
 const auto low=read("aa5641e22516f7ce27eaf3c346f086b3"),high=read("0629bc4e0f848082baa117a2e41bac5c");
 std::ofstream out("family-difference.tsv");out<<"side\ttime_s\tlane\tend_s\n"<<std::fixed<<std::setprecision(6);
 for(auto p:{std::make_pair(&low,&high),std::make_pair(&high,&low)}) {
    std::array<int,8> exclusive{},total{};double begin=1e9,end=0.;
    for(auto& e:*p.first){auto [t,l,z]=e;++total[l];if(!p.second->count(e)){++exclusive[l];begin=std::min(begin,t/1e6);end=std::max(end,t/1e6);out<<(p.first==&low?"12":"15")<<'\t'<<t/1e6<<'\t'<<l+1<<'\t'<<z/1e6<<'\n';}}
    std::cout<<"ONLY "<<(p.first==&low?"12":"15")<<" ";for(auto n:exclusive)std::cout<<n<<" ";std::cout<<" time "<<begin<<" "<<end<<" total ";for(auto n:total)std::cout<<n<<" ";std::cout<<"\n";
 }
 std::ofstream frames("family-bins.tsv");frames<<"chart\tstart_s\tkeys\tscratches\tscratch_key_same_row\tscratch_within75ms\ttightest_scratch_gap_ms\n"<<std::fixed<<std::setprecision(2);
 for(auto p:{&low,&high}){
    std::map<long long,unsigned> rm;for(auto [t,l,z]:*p)rm[t]|=1u<<l;
    std::map<long long,std::array<double,5>> bins;long long last=-10000000;
    std::vector<long long> kt;for(auto [t,m]:rm)if(m&127u)kt.push_back(t);
    for(auto [t,m]:rm){auto& b=bins[(t/2000000)*2];for(int k=0;k<7;++k)b[0]+=bool(m&(1u<<k));if(!(m&128u))continue;
       ++b[1];b[2]+=bool(m&127u);auto it=std::lower_bound(kt.begin(),kt.end(),t-75000);b[3]+=(it!=kt.end() && *it<=t+75000);
       const double dt=(t-last)/1000.;if(b[4]==0. || dt<b[4])b[4]=dt;last=t;
    }
    for(auto& [t,b]:bins){frames<<(p==&low?12:15)<<'\t'<<t;for(auto n:b)frames<<'\t'<<n;frames<<'\n';}
 }
}
