#pragma once
#include "gauge_r.hpp"
#include "weights_u.hpp"
namespace chart_radar::v53::player_u {
using Coordinates=std::array<double,193>;
inline Coordinates encode(const v44::Sections& m,const conversion::Coordinates& base,bool hard) {
    using namespace fingering;
    Coordinates x{};
    std::copy(base.begin(),base.end(),x.begin());
    size_t pos=base.size();
    const size_t moments[]={Fourth,hard?Mean:Suffix,hard?Eighth:Ending};
    for(auto slice:moments)for(size_t action=0;action<fingering::Channels;++action) {
        double total=0.;
        for(const auto& p:m.hands)total+=p[slice][action];
        x[pos++]=std::log1p(total/m.hands.size());
    }
    // The best and worst feasible assignments measure how dependent the
    // chart is on placement. Do not select just one arrangement for play.
    for(bool high:{false,true})for(auto slice:moments)for(auto a:{Effort,Endurance}) {
        double v=m.hands[0][slice][a];
        for(const auto& p:m.hands)v=high?std::max(v,p[slice][a]):std::min(v,p[slice][a]);
        x[pos++]=std::log1p(v);
    }
    for(size_t i=0;i<3;++i)for(double v:m.sequence[(hard?0:3)+i])x[pos++]=std::log1p(v);
    for(size_t j=0;j<Actions;++j)
        x[pos++]=std::log1p(m.sequence[hard?2:3][j])-std::log1p(m.sequence[hard?0:1][j]);
    // Motion contrast within each order and spread across placements.
    for(size_t q=1;q<=2;++q)for(size_t a=0;a<fingering::Channels;++a) {
        double whole=0.,other=0.;
        for(const auto& p:m.hands) {
            whole+=p[Fourth][a];other+=p[moments[q]][a];
        }
        x[pos++]=std::log1p(other/12.)-std::log1p(whole/12.);
    }
    // Keep the spread across placements on a single device separate from
    // the difference in mean load between the keyboard and controller.
    for(size_t a=0;a<fingering::Channels;++a) {
        double spread=0.,logMean[2]{};
        for(size_t device=0;device<2;++device) {
            double mean=0.,variance=0.;
            for(size_t p=device;p<12;p+=2)mean+=m.hands[p][Fourth][a];
            mean/=6.;
            logMean[device]=std::log1p(mean);
            for(size_t p=device;p<12;p+=2)variance+=fingering::sq(m.hands[p][Fourth][a]-mean);
            spread+=std::sqrt(variance/6.)/(1.+mean);
        }
        const double difference=std::abs(logMean[0]-logMean[1]);
        x[pos++]=.5*spread+weights::device*(difference-.5*spread);
    }
    return x;
}
// Match joint.inputs exactly. Use the original pair for both directions.
// No TOTAL or POOR costs, grip extrema or sequence ratios cross gauges.
inline void shareMotion(Coordinates& easy,Coordinates& hard) {
    auto mix=[&](size_t begin,size_t end) {
        for(size_t i=begin;i<end;++i) {
            const double delta=hard[i]-easy[i];
            easy[i]+=weights::early*delta;
            hard[i]-=weights::late*delta;
        }
    };
    static_assert(fingering::Channels==10 && fingering::Actions==12);
    mix(83,103);   // two non-common hand moments
    mix(115,151);  // three sequence summaries
    mix(163,183);  // two differences from whole-chart load
}
template<size_t K,size_t M,size_t N>
inline conversion::Estimate evaluate(const Coordinates& x,const conversion::Cost& costs,double ability,
        const double (&mean)[N],const double (&scale)[N],const double (&quantum)[N],
        const std::int32_t (&centers)[K][N],const double (&alpha)[K][M],const double (&price)[3][M]) {
    static_assert(N==std::tuple_size<Coordinates>::value && (M==2||M==3));
    std::array<double,N> a{};
    for(size_t j=0;j<N;++j)a[j]=(x[j]-mean[j])*scale[j];
    std::array<double,M> y{};
    for(size_t i=0;i<K;++i) {
        double sq=0.,dot=0.;
        for(size_t j=0;j<N;++j) {
            const double c=centers[i][j]*quantum[j];
            const double d=a[j]-c;
            sq+=d*d;dot+=a[j]*c;
        }
        const double d=weights::gamma*sq;
        const double k=1.+weights::linear*dot+(1.-weights::rational)*std::exp(-d)+weights::rational/(1.+d);
        for(size_t j=0;j<M;++j)y[j]+=k*alpha[i][j];
    }
    auto blend=[&](){return (1.-ability)*y[0]+ability*conversion::stars(y[1]);};
    const double neutral=blend();
    double advantage=0.;
    if constexpr(M==3) {
        for(size_t j=0;j<3;++j)y[2]-=std::asinh(costs[j])*price[j][2];
        advantage=std::exp(y[2]);
    }
    for(size_t i=0;i<3;++i)for(size_t j=0;j<2;++j)y[j]+=costs[i]*price[i][j];
    return {blend(),neutral,advantage};
}
inline std::array<double,2> estimate(const v44::Sections& m,int rank,const conversion::Actions& actions) {
    namespace e=weights::easy;
    namespace h=weights::hard;
    conversion::Input basis{};
    const auto prior=conversion::estimate(m,rank,actions,&basis);
    if(!basis.valid)return prior;
    const auto& w=weights::blend;
    auto xe=encode(m,basis.easy,false);
    auto xh=encode(m,basis.hard,true);
    shareMotion(xe,xh);
    const auto easy=evaluate(xe,basis.ec,w[0],e::mean,e::scale,e::quantum,e::center,e::alpha,e::cost);
    const auto hard=evaluate(xh,basis.hc,w[1],h::mean,h::scale,h::quantum,h::center,h::alpha,h::cost);
    const double clear=(1.-w[2])*easy.stars+w[2]*(hard.neutral-easy.advantage);
    return {w[3]*prior[0]+(1.-w[3])*clear,w[3]*prior[1]+(1.-w[3])*hard.stars};
}
inline std::array<double,2> predict(const v44::Sections& m,int rank) {
    auto z=estimate(m,rank,conversion::neutralActions(m));
    for(auto& v:z)v=std::round(100.*v)/100.;
    return z;
}
}
