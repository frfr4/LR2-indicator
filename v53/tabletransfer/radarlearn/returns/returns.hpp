#pragma once
#include "model44.hpp"
namespace return_study {
namespace cr=chart_radar;
namespace tq=cr::v53::tempo_q;
constexpr size_t classes=5;
using Features=std::array<double,2*classes>;
using Weights=std::array<double,1+2*classes>;
using Rows=std::vector<tq::Sample>;

inline Features features(const Rows& rows,const std::string& order) {
    namespace f=cr::v53::fingering;
    const f::Map kb(order.c_str(),false),pad(order.c_str(),true);
    std::array<double,classes> p4{},p8{};
    for(size_t i=1;i<rows.size();++i){
        const unsigned current=rows[i].keys, prev=rows[i-1].keys;
        const auto strike=[&](int type,unsigned returning,unsigned from,double gap) {
            if(!returning || gap<=0.)return;
            double motion=0.;
            for(const auto* map:{&kb,&pad})for(unsigned side=0;side<2;++side) {
                const auto held=map->hand[returning][side];
                if(!held)continue;
                const auto old=map->hand[from][side], next=map->hand[current][side];
                const double shared=f::count(held),change=f::count(old^next);
                // 동시에 복귀하는 손가락과 같은 손의 그립 교체를 분리한다.
                motion+=.5*shared*(1.+.16*change);
            }
            const double x=(.125/gap)*std::sqrt(motion);
            const double q=x*x*x*x;
            p4[type]+=q;p8[type]+=q*q;
        };
        const unsigned shared=current&prev;
        if(shared) {
            const int type=current==prev?(f::count(current)==1?0:1):(f::count(shared)==1?2:3);
            strike(type,shared,prev,rows[i].t-rows[i-1].t);
        }
        if(i>=3) {
            const unsigned earlier=rows[i-2].keys,older=rows[i-3].keys;
            const unsigned delayed=current&earlier&~prev;
            // 한 사이에 다른 입력이 끼고 주기적인 두 그립 복사가 아닌 복합 복귀.
            if((current!=earlier || prev!=older) && (f::count(current)>1 || f::count(prev)>1) && delayed)
                strike(4,delayed,prev,rows[i].t-rows[i-2].t);
        }
    }
    Features out{};
    for(size_t j=0;j<classes;++j){
        out[2*j]=std::pow(p4[j],.25);
        out[2*j+1]=std::pow(p8[j],1.65/8.);
    }
    return out;
}

inline double predict(double base,const Features& x,const Weights& w) {
    double out=base*w[0];
    for(size_t j=0;j<x.size();++j)out+=x[j]*w[j+1];
    return out;
}
}
