#pragma once
#include "sections.hpp"
#include "weights_q.hpp"

namespace chart_radar::v53::conversion {
using Actions=std::array<double,6>;
using Coordinates=std::array<double,55>;
using Cost=std::array<double,3>;

// Keep the end slopes on both sides of the published star ruler.
inline double stars(double x) {
    const auto& r=weights::ruler;
    size_t i=1;
    while(i+1<std::size(r) && r[i]<x)++i;
    return double(i)+(x-r[i-1])/(r[i]-r[i-1]);
}
template<size_t N,size_t K>
inline double evaluate(const Coordinates& x,const Cost& cost,double abilityWeight,
                       const double (&mean)[N],const double (&scale)[N],
                       const double (&centers)[K][N],const double (&alpha)[K][2],
                       const double (&price)[3][2]) {
    std::array<double,N> a{};
    for(size_t j=0;j<N;++j)a[j]=(x[j]-mean[j])*scale[j];
    std::array<double,2> y{};
    for(size_t i=0;i<K;++i) {
        double sq=0.,dot=0.;
        for(size_t j=0;j<N;++j) {
            const double d=a[j]-centers[i][j];
            sq+=d*d;dot+=a[j]*centers[i][j];
        }
        const double k=1.+std::exp(-.24*sq)+.75*dot;
        for(size_t j=0;j<2;++j)y[j]+=k*alpha[i][j];
    }
    for(size_t i=0;i<3;++i)for(size_t j=0;j<2;++j)y[j]+=cost[i]*price[i][j];
    return (1.-abilityWeight)*y[0]+abilityWeight*stars(y[1]);
}
inline Actions neutralActions(const v44::Sections& m) {
    Actions v{};
    for(size_t i=0;i<v.size();++i) {
        auto row=m.actions[i];
        row[field::Risk]=0.;
        v[i]=returns_o::effortAt(i,row,true);
    }
    return v;
}
inline std::array<double,2> estimate(const v44::Sections& m,int rank,const Actions& actions) {
    using namespace gauge47;
    const auto& g=m.gaugePath;
    const int n=int(m.heads);
    if(n<=0 || !(m.normalTotal>0.))return {};
    const double neutralEasy=g[EasyCap]-g[EasyVsDefault];
    const double neutralHard=g[HardCap]-g[HardVsDefault];
    if(!(neutralEasy>0.) || !(neutralHard>0.) || !(g[EasyCap]>0.))return {};
    Coordinates x{};
    x[0]=std::log1p(m.duration);x[1]=std::log1p(m.heads);x[2]=std::log1p(m.avgDensity);
    x[3]=rank;x[4]=std::log(neutralEasy);x[5]=std::log(neutralHard);
    double high=0.,sum=0.;
    for(size_t i=0;i<actions.size();++i) {
        const double v=actions[i];high=std::max(high,v);sum+=v*v;x[6+i]=std::log1p(v);
    }
    x[12]=std::log1p(high);x[13]=std::log1p(std::sqrt(sum));
    size_t pos=14;
    for(size_t j=0;j<m.recovery.size();++j)if(j!=11)x[pos++]=std::log1p(m.recovery[j]);
    for(auto a:detailOrder)x[pos++]=std::log1p(m.human[a][6]);
    // EASY can recover. Compare the ending to the whole chart at nominal gain.
    x[pos++]=x[4]-x[5];x[pos++]=x[22]-x[23];
    const int baseline[]={19,14,15,16,33,34,35,17};
    for(int i=0;i<8;++i)x[pos++]=x[25+i]-x[baseline[i]];
    const int total=m.total>=1.?int(m.total):int(m.normalTotal);
    const auto ruleNow=rule(n,total);
    // The signed recovery ratio is -log(1 - LOW.REC) before UI conversion.
    // The normalized replay isolates extra end pressure at the actual gain.
    const Cost easyCost={std::log(m.normalTotal/total),std::log1p(m.recovery[11])-x[22],
                         std::log(g[EasyCap]/neutralEasy)};
    // HARD changes only when the real damage rule changes. The reference
    // 10-point loss allows eleven consecutive POORs with low-life mitigation.
    const Cost hardCost={std::log(ruleNow.poor/10.),
                         std::log(12./(1.+poorBudget(ruleNow))),0.};
    namespace e=weights::easy;
    namespace h=weights::hard;
    return {evaluate(x,easyCost,1.,e::mean,e::scale,e::center,e::alpha,e::cost),
            evaluate(x,hardCost,.65,h::mean,h::scale,h::center,h::alpha,h::cost)};
}
inline std::array<double,2> predict(const v44::Sections& m,int rank) {
    auto z=estimate(m,rank,neutralActions(m));
    for(auto& v:z)v=std::round(100.*v)/100.;
    return z;
}
}
