#pragma once
#include "gauge_reference.hpp"
#include <array>
#include <vector>
#include <cmath>
namespace chart_radar::v53::debt {
// Each entry is work incurred at a real onset. No choice of window lengths.
// Neutral measurements are identical under changes to the TOTAL header.
using Features=std::array<double,24>;
struct Row {double work,heads,rate,stamina,rehit,grip,skew,scratch;};
inline double fourth(double x){const double t=x*x;return t*t;}
inline double hard(const std::vector<Row>& rows) {
    // Largest sum(work)/(life + .1 * heads) over ALL contiguous intervals.
    // At a trial ratio retain the smallest prefix of work - ratio * recovery.
    constexpr double life=68.+30./.6;
    double hi=0.,lo=0.;
    for(auto r:rows)hi+=r.work;
    hi/=life;
    for(int trial=0;trial<40;++trial) {
        const double q=(lo+hi)*.5;
        double debt=0.;bool fail=false;
        for(auto r:rows) {
            debt=std::max(0.,debt+r.work-q*.1*r.heads);
            if(debt>q*life){fail=true;break;}
        }
        if(fail)lo=q;else hi=q;
    }
    return (lo+hi)*.5;
}
inline double easy(const std::vector<Row>& rows,double gain) {
    // A full EASY gauge has 20 points to spare. Every subsequent head
    // offers recovery. Evaluate every possible last time at full health.
    double sum=0.,heads=0.,worst=0.;
    for(auto i=rows.rbegin();i!=rows.rend();++i) {
        sum+=i->work;heads+=i->heads;
        worst=std::max(worst,sum/(20.+gain*heads));
    }
    return worst;
}
template<class Frames> Features measure(const Frames& full,double total,int n) {
    Features f{};
    if(n<=0)return f;
    std::vector<Row> rows;
    std::array<double,2> hand{};unsigned prior=0;
    double prev=0.,fast=0.,slow=0.,count=0.,area=0.,four=0.,eight=0.;
    std::array<double,8> recent{};
    for(const auto& row:full) {
        unsigned keys=(row.keys&127u)|(row.scratch?128u:0u);
        if(!keys)continue;
        const double dt=row.t-prev;prev=row.t;
        const double decay=std::exp(-dt/.36);
        fast*=decay;slow*=std::exp(-dt/3.6);
        double width=0.,repeat=0.;
        for(int j=0;j<8;++j) {
            recent[j]*=decay;
            if(keys&(1u<<j)){++width;repeat+=recent[j]++; }
        }
        const double cost=width+(row.scratch?.45:0.);
        const double rate=(fast+.5*cost)/.36;
        const double stamina=(slow+.5*cost)/3.6;
        const double rehit=repeat/width/.36;
        const double load=rate+.32*stamina+1.15*rehit;
        fast+=cost;slow+=cost;
        double fresh=0.,same=0.;
        for(double& v:hand)v*=decay;
        for(int j=0;j<8;++j)if(keys&(1u<<j)) {
            hand[j==3?(hand[0]<=hand[1]?0:1):int(j>3 && j<7)]+=1.;
            if(prior&(1u<<j))++same;else ++fresh;
        }
        prior=keys;
        const double grip=std::sqrt(fresh*same);
        const double skew=std::abs(hand[0]-hand[1])/.36;
        const double work=width*fourth(load);
        rows.push_back({work,width,rate,stamina,rehit,grip,skew,double(row.scratch)});count+=width;four+=work;eight+=work*fourth(load);area+=width*load;
        f[0]=std::max(f[0],rate);f[1]=std::max(f[1],stamina);f[2]=std::max(f[2],rehit);
        f[3]+=width*width;f[4]+=repeat;
    }
    if(count==0.)return f;
    f[3]/=count;f[4]/=count;f[5]=area/count;
    f[6]=std::pow(four/count,.25);f[7]=std::pow(eight/count,.125);
    const double normal=defaultGaugeTotal(n);
    const double gain=1.2*normal/count;
    f[8]=std::pow(4.8*easy(rows,gain),.25);
    f[9]=std::pow(10.*hard(rows),.25);
    f[10]=std::pow(4.8*four/(1.2*normal-60.),.25);
    f[11]=std::pow(4.8*easy(rows,1.2*(total>=1.?int(total):normal)/count),.25);
    // Weight every head by the fraction of unrepaired EASY damage,
    // measured in nominal recovery units rather than elapsed seconds.
    double after=0.,w=0.;
    for(auto i=rows.rbegin();i!=rows.rend();++i) {
        const double weight=std::exp(-after/20.)*(-std::expm1(-gain*i->heads/20.));
        const double load=std::pow(i->work/i->heads,.25);
        f[12]+=weight*load;f[13]+=weight*i->rate;f[14]+=weight*i->stamina;
        f[15]+=weight*i->rehit;f[16]+=weight*i->grip;f[17]+=weight*i->skew;
        f[18]+=weight*i->scratch;f[19]+=weight*i->heads;
        f[20]+=i->heads*i->grip;f[21]+=i->heads*i->skew;
        f[22]+=i->heads*i->scratch;f[23]=std::max(f[23],i->skew);
        after+=gain*i->heads;w+=weight;
    }
    for(int j=12;j<20;++j)f[j]/=w;
    for(int j=20;j<23;++j)f[j]/=count;
    return f;
}
}
