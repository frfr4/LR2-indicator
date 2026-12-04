#pragma once
#include "hands_s.hpp"
namespace chart_radar::v53::fingering {
// The same sequence of grips can be a familiar cycle or an unpredictable
// read. The sequence model uses only already-seen onsets, never the title.
constexpr size_t Actions=12;
using Phase=std::array<double,Actions>;
using Sequence=std::array<Phase,6>;
template<class Rows> Sequence sequence(const Rows& full,double normal) {
    struct Input {double n;Phase cost;};
    std::vector<Input> inputs;inputs.reserve(full.size());
    std::vector<unsigned> pairs(256*256);
    std::array<unsigned,256> freq{};
    std::array<double,8> laneTime{},gap{},finger{};
    laneTime.fill(-1.);
    unsigned prev=0,older=0;double prior=-1.,lastInterval=0.;
    double heads=0.,flow=0.,read=0.,carry=0.,running=0.;
    for(const auto& r:full) {
        const unsigned k=(unsigned(r.keys)&127u)|(r.scratch?128u:0u);
        if(!k)continue;
        const double n=count(k),t=r.t,dt=prior<0.?0.:t-prior;
        const double decay=std::exp(-dt/.22);
        const double strain=prior<0.?0.:1./(.042+dt);
        const double beat=lastInterval>0.?std::abs(dt-lastInterval)/(dt+lastInterval):0.;
        double repeat=0.,worst=0.,jitter=0.,local=0.;
        for(int i=0;i<8;++i) {
            finger[i]*=decay;
            if(!(k&(1u<<i)))continue;
            if(laneTime[i]>=0.) {
                const double since=t-laneTime[i],rush=1./(since+.040);
                repeat+=rush;worst=std::max(worst,rush);
                jitter+=gap[i]>0.?rush*std::abs(gap[i]-since)/(gap[i]+since):0.;
                gap[i]=since;
            }
            local+=finger[i];finger[i]+=1.;laneTime[i]=t;
        }
        const unsigned both=count(k&prev),fresh=count(k&~prev);
        const double surprise=std::log((freq[prev]+1.)/(pairs[prev*256+k]+1.));
        const double uncommon=std::log((inputs.size()+1.)/(freq[k]+1.));
        const double movement=std::sqrt(double(count(k^prev)));
        const double width=std::sqrt(n);
        const double pause=decay*count(k&older&~prev);
        const double slip=strain*std::sqrt(n*count(prev))*(1.+beat);
        flow=decay*flow+n;read=decay*read+width*(1.+.15*surprise);
        running=std::exp(-dt/2.25)*running+n;
        carry=std::exp(-dt/17.)*carry+n*running/2.25;
        Phase x={strain*width,slip,worst,repeat/n,jitter/n,
                 strain*(both+pause),strain*movement,strain*beat*width,
                 read/.22,flow/.22,carry/17.,
                 (flow+local/n)/.22+.8*worst+.5*slip+.4*read/.22+.35*uncommon*width};
        inputs.push_back({n,x});heads+=n;
        ++pairs[prev*256+k];++freq[k];
        older=prev;prev=k;prior=t;lastInterval=dt;
    }
    Sequence out{};
    if(!heads || normal<=0.)return out;
    const double gain=1.2*normal/heads;
    double after=0.;
    for(auto it=inputs.rbegin();it!=inputs.rend();++it) {
        const double n=it->n;
        const double w=std::exp(-after/20.)*(-std::expm1(-gain*n/20.));
        after+=n*gain;
        for(size_t j=0;j<Actions;++j) {
            const double v=it->cost[j],p=fourth(v);
            out[0][j]+=n*v;out[1][j]+=n*p;out[2][j]+=n*p*p;
            out[3][j]=std::max(out[3][j],gain*out[1][j]/(20.+after));
            out[4][j]+=w*v;out[5][j]+=w*p;
        }
    }
    for(size_t j=0;j<Actions;++j) {
        out[0][j]/=heads;out[1][j]=root(out[1][j]/heads);out[2][j]=std::sqrt(root(out[2][j]/heads));
        out[3][j]=root(out[3][j]);out[5][j]=root(out[5][j]);
    }
    return out;
}
}
