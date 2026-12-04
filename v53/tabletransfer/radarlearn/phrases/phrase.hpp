#pragma once
#include "model44.hpp"
#include <bitset>
#include <random>

namespace phrase_study {
using fgmap=chart_radar::v53::fingering::Map;
using Key=std::pair<double,unsigned>;
using Rows=std::vector<Key>;
enum Motion { Distributed, NewRoute, RhythmChange, FingerCrossing, ChordTransfer, FixedJack, Predictable, Motions };
enum Moment { Peak, Work, Carry, Moments };
using Signature=std::array<std::array<double,Moments>,Motions>;
inline unsigned count(unsigned k) {return std::bitset<8>(k).count();}

// 한 손에 세 개의 서로 다른 손가락이 연속 출현할 때, 가운데 손가락에서
// 운지 방향을 바꾸는 경로를 센다. 운지·배치 12조건을 학습 표본 하나 안에서 평균한다.
inline double crossing(unsigned a,unsigned b,unsigned c) {
    static const auto maps=[] {
        std::vector<fgmap> out;
        for(auto s:chart_radar::v53::fingering::orders)
            for(bool pad:{false,true}) out.emplace_back(s,pad);
        return out;
    }();
    // 같은 원래 그립 삼중항은 언제나 같은 기하값을 가진다.
    static std::unordered_map<unsigned,double> costs;
    const auto key=(a<<14)|(b<<7)|c;
    if(auto it=costs.find(key);it!=costs.end())return it->second;
    double total=0.;
    for(const auto& m:maps)for(int side=0;side<2;++side) {
        auto x=m.hand[a][side],y=m.hand[b][side],z=m.hand[c][side];
        for(unsigned i=0;i<4;++i)if(x & (1u<<i))
            for(unsigned j=0;j<4;++j)if(j!=i && (y & (1u<<j)))
                for(unsigned k=0;k<4;++k)if(k!=i && k!=j && (z & (1u<<k)))
                    total+=double((i<j)!=(j<k));
    }
    return costs[key]=total/(maps.size()*double(count(a)*count(b)*count(c)));
}

inline Signature measure(const Rows& rows) {
    Signature out{};
    std::array<double,Motions> held{};
    // 레인쌍의 지난 후속 그립을 기억한다. 현재 행은 대조한 다음에만 저장한다.
    std::array<unsigned,128*128> successors{};
    for(size_t i=2;i<rows.size();++i) {
        const auto [ta,a]=rows[i-2];
        const auto [tb,b]=rows[i-1];
        const auto [tc,c]=rows[i];
        const double prev=tb-ta,dt=tc-tb;
        if(!(prev>0. && dt>0.))throw std::runtime_error("건반 시계 순서 오류");
        const double rate=2./(prev+dt);
        const auto n=count(c);
        const double clean=double(count(a & ~(b|c)))*count(b & ~(a|c))*count(c & ~(a|b))
                             /(count(a)*count(b)*double(n));
        auto& predicted=successors[(a<<7)|b];
        const bool repeatedRoute=predicted==c;
        predicted=c;
        const double turn=clean>0.?crossing(a,b,c):0.;
        const double shared=count(b&c);
        std::array<double,Motions> force{clean,clean*(!repeatedRoute),clean*std::abs(std::log(dt/prev)),
            clean*turn,double(!shared)*std::sqrt(double((count(b)-1)*(n-1))),
            shared,clean*repeatedRoute};
        const double decay=std::exp(-dt/.24);
        for(unsigned j=0;j<Motions;++j) {
            const double instantaneous=force[j]*rate;
            auto& x=out[j];
            x[Peak]=std::max(x[Peak],instantaneous);
            x[Work]+=instantaneous*instantaneous*(prev+dt)*.5;
            held[j]=held[j]*decay+force[j];
            x[Carry]=std::max(x[Carry],held[j]/.24);
        }
    }
    for(auto& x:out)x[Work]=std::sqrt(x[Work]);
    return out;
}

inline Rows shuffle(const Rows& original,unsigned seed) {
    auto out=original;
    std::mt19937 random(seed);
    std::array<std::vector<unsigned>,8> group;
    for(auto [t,m]:original)group[count(m)].push_back(m);
    for(auto& g:group)std::shuffle(g.begin(),g.end(),random);
    for(auto& [t,m]:out) {
        auto& g=group[count(m)];m=g.back();g.pop_back();
    }
    return out;
}
}
