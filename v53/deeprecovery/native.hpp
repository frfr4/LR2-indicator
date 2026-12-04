#pragma once
#include "model44.hpp"
#include "../endingstudy/ending.hpp"
#include <fstream>

namespace deep_recovery {
namespace player=chart_radar::v53::player_s;
namespace gauge=chart_radar::v53::conversion;
using Coordinates=std::array<double,187>;
using Costs=std::array<double,24>;
using Measured=std::array<double,108>;

struct Model {
    Coordinates mean{},scale{};
    std::vector<Coordinates> centers;
    std::vector<std::array<double,3>> alpha;
    std::array<std::array<double,3>,24> price{};
    std::array<double,21> priceScale{};
    explicit Model(const char* path) {
        std::ifstream in(path);
        size_t n;
        if (!(in>>n) || n!=1710) throw std::runtime_error("EASY 중심 수 불일치");
        auto read=[&](auto& row) { for(auto& x:row) if (!(in>>x)) throw std::runtime_error("EASY 계수 누락"); };
        centers.resize(n); alpha.resize(n);
        read(priceScale);read(mean);read(scale);
        for(auto& r:centers) read(r);
        for(auto& r:alpha) read(r);
        for(auto& r:price) read(r);
    }

    double part(const Coordinates& x,const Costs& cost) const {
        Coordinates z{};
        for(size_t j=0;j<x.size();++j) z[j]=(x[j]-mean[j])*scale[j];
        std::array<double,3> y{};
        for(size_t i=0;i<centers.size();++i) {
            double sq=0.,dot=0.;
            for(size_t j=0;j<z.size();++j) {
                const double d=z[j]-centers[i][j];
                sq+=d*d; dot+=z[j]*centers[i][j];
            }
            const double k=1.+std::exp(-player::weights::gamma*sq)+player::weights::linear*dot;
            for(size_t j=0;j<3;++j) y[j]+=k*alpha[i][j];
        }
        for(size_t j=0;j<cost.size();++j) {
            y[0]+=cost[j]*price[j][0];y[1]+=cost[j]*price[j][1];
            y[2]-=std::asinh(cost[j])*price[j][2];
        }
        const auto& b=player::weights::blend;
        return (1.-b[2])*((1.-b[0])*y[0]+b[0]*gauge::stars(y[1]))-b[2]*std::exp(y[2]);
    }

    double easy(const chart_radar::v44::Sections& m,int rank,const gauge::Actions& actions,
                const Measured& measurements) const {
        gauge::Input basis{};
        const auto prior=gauge::estimate(m,rank,actions,&basis);
        if(!basis.valid) return prior[0];
        const auto baseline=player::encode(m,basis.easy,false);
        Coordinates x{}; std::copy(baseline.begin(),baseline.end(),x.begin());
        Costs cost{}; std::copy(basis.ec.begin(),basis.ec.end(),cost.begin());
        for(size_t p=0;p<3;++p) {
            const size_t i=163+8*p, j=3+7*p;
            double whole=0.,actual=0.;
            for(size_t dev=0;dev<2;++dev) {
                double flat=0.,mean=0.,real=0.,minimum=INFINITY,maximum=0.,rmin=INFINITY,rmax=0.;
                std::array<double,6> values{};
                for(size_t order=0;order<6;++order) {
                    const size_t n=(order*2+dev)*9+p*3;
                    flat+=measurements[n]; values[order]=measurements[n+1];
                    mean+=values[order];real+=measurements[n+2];
                    minimum=std::min(minimum,values[order]);maximum=std::max(maximum,values[order]);
                    rmin=std::min(rmin,measurements[n+2]);rmax=std::max(rmax,measurements[n+2]);
                }
                flat/=6.;mean/=6.;real/=6.; whole+=mean;actual+=real;
                double var=0.;for(double v:values) var+=(v-mean)*(v-mean);
                x[i+dev]=std::log1p(flat); x[i+2+dev]=std::log(mean/flat);
                x[i+4+dev]=std::sqrt(var/6.)/(1.+mean);x[i+6+dev]=std::log(maximum/minimum);
                cost[j+1+dev]=priceScale[7*p+1+dev]*std::log(real/mean);
                cost[j+3+dev]=priceScale[7*p+3+dev]*std::log(rmax/maximum);
                cost[j+5+dev]=priceScale[7*p+5+dev]*std::log(rmin/minimum);
            }
            cost[j]=priceScale[7*p]*std::log(actual/whole);
        }
        namespace h=player::weights::hard;
        const auto hard=player::evaluate(player::encode(m,basis.hard,true),basis.hc,player::weights::blend[1],
                                         h::mean,h::scale,h::quantum,h::center,h::alpha,h::cost);
        return .2*prior[0]+.8*(part(x,cost)+player::weights::blend[2]*hard.neutral);
    }
};

struct Exposure {
    using Loads=std::vector<ending_study::Load>;
    std::array<Loads,36> layouts{};
    int heads=0; double normal=0.;
    Measured neutral{};
    template<class Rows> Exposure(const Rows& frames,int n,double nominal):heads(n),normal(nominal) {
        std::vector<ending_study::Row> rows;
        int count=0;
        for(const auto& f:frames) if(f.keys||f.scratch) {
            rows.push_back({f.t,unsigned(f.keys),unsigned(f.scratch)});
            count+=ending_study::hands::count(f.keys)+int(f.scratch);
        }
        if(count!=heads) throw std::runtime_error("타건 시작점 합과 노트 수 불일치");
        for(size_t i=0;i<12;++i) {
            const bool device=i%2;
            auto work=ending_study::measure(rows,ending_study::hands::Map(ending_study::hands::orders[i/2],device),device);
            for(size_t p=0;p<3;++p) {
                auto& powered=layouts[i*3+p]; powered=work;
                for(auto& hit:powered) for(auto& v:hit.work) {
                    if(p==0) v=std::sqrt(v);
                    if(p==2) v*=std::sqrt(v);
                }
                for(size_t order=0;order<2;++order)
                    neutral[i*9+p*3+order]=std::pow(ending_study::capacity(powered,heads,normal,order!=0),2./(p+1));
            }
        }
    }
    Measured at(double total) const {
        auto out=neutral;
        for(size_t i=0;i<12;++i) for(size_t p=0;p<3;++p) {
            const size_t k=i*9+p*3;
            out[k+2]=(total==normal)?out[k+1]:
                std::pow(ending_study::capacity(layouts[i*3+p],heads,total,true),2./(p+1));
        }
        return out;
    }
};
}
