#pragma once
#include "hands_s.hpp"
#include <limits>
#include <stdexcept>
#include <string>

namespace flex_study {
namespace hands=chart_radar::v53::fingering;
struct Edge {double t;unsigned heads,starts,releases,heldBefore,heldAfter;};
struct Map {
    unsigned center=0,head[2][256]{};
    std::array<unsigned,2> finger{};
    bool controller;
    Map(const std::string& order,bool device,bool rightDeck=false):controller(device) {
        constexpr unsigned kb[]{8,4,2,1,2,4,8},pad[]{1,4,2,2,1,4,8};
        finger={2u,device?2u:1u};
        for(unsigned slot=0;slot<7;++slot) {
            const auto lane=unsigned(order[rightDeck?6-slot:slot]-'1');
            if(slot==3){center=1u<<lane;continue;}
            for(unsigned mask=0;mask<256;++mask)if(mask&(1u<<lane))
                head[slot>3][mask]|=device?pad[slot]:kb[slot];
        }
    }
};
struct Result {
    double fixed=0.,bestFixed=0.,flex=0.;
    int heads=0,centerHeads=0,blockedHeads=0,blockedHoldRows=0;
};
constexpr double INF=std::numeric_limits<double>::infinity();

// The outer keys are deterministic. Only the hand assigned the previous central head is a state.
template<class Edges>
Result play(const Edges& edges,const Map& map,const std::vector<unsigned>* forced=nullptr) {
    Result r;
    double cost[2]{},constant[2]{},fast[2]{},slow[2]{},debt[2][4]{};
    double last=0.,priorCenter=0.;
    for(const auto& e:edges) {
        const double dt=e.t-last;
        if(dt<0. || !std::isfinite(dt))throw std::runtime_error("타건 순서");
        const double decay=std::exp(-dt/.24),rest=std::exp(-dt/2.8);
        const auto occupied=e.heldBefore & ~e.releases;
        const bool center=(e.heads&map.center)!=0;
        const bool held=(occupied&map.center)!=0;
        r.heads+=int(hands::count(e.heads));
        const double previous=r.centerHeads?std::exp(-(e.t-priorCenter)/.24):0.;
        double edgeCost[2]{},channel[2]{};
        bool legal[2]{};
        for(int side=0;side<2;++side) {
            fast[side]*=decay;slow[side]*=rest;
            for(auto& x:debt[side])x*=decay;
            const unsigned grip=map.head[side][e.heads],pinned=map.head[side][occupied];
            const double wheel=!side&&(e.heads&128)?(map.controller?1.70:1.05):0.;
            const double heldWheel=!side&&(occupied&128)?(map.controller?1.70:1.05):0.;
            channel[side]=hands::count(grip)+wheel;
            int finger=map.finger[side]==1u?0:1;
            legal[side]=((grip|pinned)&map.finger[side])==0;
            // A head on the finger that last took the centre is also a return, even
            // when another hand takes the centre on this row.
            if(grip&map.finger[side]) {
                cost[side]+=previous;constant[side]+=previous;
            }
            edgeCost[side]=1.+fast[side]+.34*slow[side]+1.20*debt[side][finger]+
                channel[side]+.68*(hands::count(pinned)+heldWheel)+(!side?.42:0.);
            if(held&&!legal[side]) {
                cost[side]=INF;constant[side]=INF;
                if(side==0)++r.blockedHoldRows;
            }
        }
        if(center) {
            const unsigned allow=forced?(*forced).at(r.centerHeads):3u;
            double next[2];
            for(int side=0;side<2;++side) {
                next[side]=legal[side]&&(allow&(1u<<side))?
                    edgeCost[side]+std::min(cost[side]+1.20*previous,cost[1-side]):INF;
                constant[side]=legal[side]?constant[side]+edgeCost[side]+1.20*previous:INF;
            }
            cost[0]=next[0];cost[1]=next[1];
            r.blockedHeads+=!legal[0];++r.centerHeads;priorCenter=e.t;
        }
        for(int side=0;side<2;++side) {
            fast[side]+=channel[side];slow[side]+=channel[side];
            const auto grip=map.head[side][e.heads];
            for(int k=0;k<4;++k)if(grip&(1u<<k))debt[side][k]+=1.;
        }
        last=e.t;
    }
    r.fixed=constant[1];r.bestFixed=std::min(constant[0],constant[1]);r.flex=std::min(cost[0],cost[1]);
    return r;
}
inline std::vector<Edge> rearranged(const std::vector<Edge>& rows,const std::string& order) {
    auto transform=[&](unsigned mask) {
        unsigned result=mask&128;
        for(int slot=0;slot<7;++slot)if(mask&(1u<<(order[slot]-'1')))result|=1u<<slot;
        return result;
    };
    auto ret=rows;
    for(auto& e:ret) {
        e.heads=transform(e.heads);e.starts=transform(e.starts);e.releases=transform(e.releases);
        e.heldBefore=transform(e.heldBefore);e.heldAfter=transform(e.heldAfter);
    }
    return ret;
}
inline void same(const Result& a,const Result& b) {
    if(a.heads!=b.heads||a.centerHeads!=b.centerHeads||a.blockedHeads!=b.blockedHeads||
       a.blockedHoldRows!=b.blockedHoldRows||std::abs(a.fixed-b.fixed)>1e-10||
       std::abs(a.bestFixed-b.bestFixed)>1e-10||std::abs(a.flex-b.flex)>1e-10)
        throw std::runtime_error("배치별 시계·손동작 보존");
}
inline void controls() {
    const std::vector<Edge> change{
        {0.,112,0,0,0,0},{.04,112,0,0,0,0},{.08,8,0,0,0,0},
        {.50,3,0,0,0,0},{.54,3,0,0,0,0},{.58,8,0,0,0,0},
        {1.,112,0,0,0,0},{1.04,112,0,0,0,0},{1.08,8,0,0,0,0}};
    const std::vector<Edge> chord{{0.,12,0,0,0,0},{.07,12,0,0,0,0}};
    const std::vector<Edge> hold{{0.,112,0,0,0,0},{.04,112,0,0,0,0},
        {.08,8,8,0,0,8},{.10,4,0,0,8,8},{.20,0,0,8,8,0}};
    const std::vector<Edge> deck{{0.,129,0,0,0,0},{.05,129,0,0,0,0},{.10,8,0,0,0,0}};
    for(bool device:{false,true}) {
        const Map normal("1234567",device);
        auto a=play(change,normal),b=play(chord,normal),c=play(hold,normal);
        if(!(a.flex<a.bestFixed&&std::abs(b.flex-b.fixed)<1e-12&&b.blockedHeads==2&&
             std::abs(c.flex-c.fixed)<1e-12&&c.blockedHoldRows>0))throw std::runtime_error("교대·충돌·LN 대조");
        auto reversed=play(rearranged(change,"7654321"),Map("1234567",device,true));
        if(std::abs(reversed.flex-a.flex)>1e-12)throw std::runtime_error("손·덱 반사");
        auto fixed=play(deck,normal),keysOnlyMirror=play(deck,Map("7654321",device));
        if(std::abs(fixed.fixed-keysOnlyMirror.fixed)<1e-9)throw std::runtime_error("건반 미러 구별");
        double brute=INF;
        for(int mask=0;mask<(1<<a.centerHeads);++mask) {
            std::vector<unsigned> path(a.centerHeads);
            for(int j=0;j<a.centerHeads;++j)path[j]=1u<<((mask>>j)&1);
            brute=std::min(brute,play(change,normal,&path).flex);
        }
        if(std::abs(brute-a.flex)>1e-10)throw std::runtime_error("최단경로 전수 대조");
        // Reindex every contact together, including release-only rows. Comparing
        // both representations catches lane/strike-order and hand/deck confusion.
        auto physical=change;
        for(auto e:hold){e.t+=2.;physical.push_back(e);}
        for(auto e:deck){e.t+=3.;physical.push_back(e);}
        for(const std::string order:hands::orders) {
            const auto routed=play(physical,Map(order,device));
            const auto moved=rearranged(physical,order);
            same(routed,play(moved,normal));
            same(routed,play(rearranged(moved,"7654321"),Map("1234567",device,true)));
            double lastFixed=0.,lastFlex=0.;
            for(double speed:{.98,1.,1.02}) {
                auto scaled=physical;
                for(auto& e:scaled)e.t/=speed;
                const auto r=play(scaled,Map(order,device));
                if(r.heads!=routed.heads||r.centerHeads!=routed.centerHeads||
                   r.blockedHoldRows!=routed.blockedHoldRows||r.blockedHeads!=routed.blockedHeads||
                   r.fixed+1e-10<lastFixed||r.flex+1e-10<lastFlex)
                    throw std::runtime_error("순수 가속 대조");
                lastFixed=r.fixed;lastFlex=r.flex;
            }
        }
        auto flat=play(std::vector<Edge>{{0.,1,0,0,0,0},{.1,64,0,0,0,0}},normal);
        if(flat.flex!=0. || flat.fixed!=0.)throw std::runtime_error("중앙 없는 반례");
    }
}
template<class Edges>
void emit(const std::string& md,const Edges& rows,double total) {
    std::cout<<md<<'\t'<<total;
    for(auto order:hands::orders)for(bool controller:{false,true}) {
        const auto r=play(rows,Map(order,controller));
        if(!std::isfinite(r.flex)||r.flex>r.bestFixed+1e-7||r.bestFixed>r.fixed+1e-7)
            throw std::runtime_error("비용 불일치");
        std::cout<<'\t'<<r.heads<<'\t'<<r.centerHeads<<'\t'<<r.blockedHeads<<'\t'<<r.blockedHoldRows<<'\t'
            <<r.fixed<<'\t'<<r.bestFixed<<'\t'<<r.flex;
    }
    std::cout<<'\n';
}
} // namespace flex_study
