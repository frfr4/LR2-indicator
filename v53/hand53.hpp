#pragma once
#include "pattern50.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

namespace chart_radar::v53 {
// Motion is recorded in quarter-second bins. Each scratch/hand interaction is
// measured at its actual onset before any rolling window is summarized.
constexpr double binSeconds=.25;
enum Channel { KeyHeads, BusyHand, Retaps, GripChanges, FreshKeys, HeldContacts,
               ScratchHeads, ScratchRepeats, KeyboardTogether, PlatterTogether,
               MixedHands, ScratchHold, Channels };
using MotionRow=std::array<double,Channels>;
enum Summary { Max1, Max4, Max12, Top10, Dose, Q95, Summaries };
struct Motion {
    std::array<std::array<double,Summaries>,Channels> signal{};
    std::array<double,Channels> fourStart{};
    double length=0.,unclassified=0.,coupled=0.;
};
inline int countKeys(unsigned mask) {
    int n=0;
    while(mask){mask&=mask-1;++n;}
    return n;
}
inline double taper(double gap,double width) {
    return std::max(0.,1.-std::abs(gap)/width);
}
inline void summarizeMotion(const std::vector<MotionRow>& bins,Motion& out) {
    if(bins.empty())return;
    for(int width:{4,16,48}) {
        const int slot=width==4?Max1:width==16?Max4:Max12;
        MotionRow total{};
        std::array<std::vector<double>,Channels> distribution;
        const double seconds=width*binSeconds;
        for(size_t i=0;i<bins.size();++i) {
            for(size_t j=0;j<Channels;++j) {
                total[j]+=bins[i][j];
                if(i>=size_t(width))total[j]-=bins[i-width][j];
                const double rate=std::max(0.,total[j])/seconds;
                if(rate>out.signal[j][slot]){
                    out.signal[j][slot]=rate;
                    if(width==16)out.fourStart[j]=std::max(0.,(double(i)+1.-width)*binSeconds);
                }
                if(width==16 && (i+1>=size_t(width)||i+1==bins.size()))distribution[j].push_back(rate);
            }
        }
        if(width==16)for(size_t j=0;j<Channels;++j){
            auto& v=distribution[j];
            std::sort(v.begin(),v.end());
            const size_t n=std::max<size_t>(1,(v.size()+9)/10);
            double upper=0.,square=0.;
            for(size_t i=0;i<v.size();++i){square+=v[i]*v[i];if(i+n>=v.size())upper+=v[i];}
            out.signal[j][Top10]=upper/n;out.signal[j][Dose]=std::sqrt(square/v.size());
            out.signal[j][Q95]=v[size_t(.95*(v.size()-1))];
        }
    }
}
// Irregular onsets compete for TECH only after the identifiable key demand
// has been accounted for. Evaluate the evidence at the same onset, so a jack
// section cannot suppress genuine unresolved coordination in a later section.
template<class Frames> double residualTechnical(const Frames& frames,double& coupled) {
    std::vector<v50::Hit> hits;
    for(const auto& f:frames)if(f.keys)
        hits.push_back({f.t,f.beat,hits.empty()?1.:std::max(.001,f.t-hits.back().t),
                        unsigned(f.keys)&127u,unsigned(f.holds)&127u});
    if(hits.size()<3)return 0.;
    const auto learned=v50::repeatedMotifs(hits);
    std::vector<v47::PressureRow> bins(size_t(hits.back().t/v47::motorStep)+1);
    v51::GripLine grips;
    std::array<double,7> last,previous;last.fill(-100.);previous.fill(-200.);
    for(size_t i=0;i<hits.size();++i) {
        const auto& h=hits[i];const auto contact=grips.strike({h.t,h.keys});
        const double candidate=v50::technicalEffort(hits,i,learned[i]);
        double repeated=0.;
        for(int k=0;k<7;++k)if(h.keys&(1u<<k)) {
            const double gap=h.t-last[k],old=last[k]-previous[k];
            const double regular=v47::ramp(1.-std::abs(std::log2(std::max(.001,old)/std::max(.001,gap)))/.85);
            repeated+=v47::ramp(v50::rehit(gap))*(.4+.6*regular*v47::urgency(old,.27,.12));
            previous[k]=last[k];last[k]=h.t;
        }
        if(contact.pressure>0. && repeated>0.) {
            auto& bin=bins[size_t(h.t/v47::motorStep)];
            // Credit a shared finger only when the grip detector independently
            // observed a returning, changing grip at precisely the same onset.
            bin[2]+=std::sqrt(contact.pressure*repeated);
        }
        if(candidate<=0.)continue;
        const double width=countKeys(h.keys);
        const double grip=1.-std::exp(-1.4*contact.pressure);
        const double split=v47::ramp(v50::splitEffort(hits,i));
        const auto& b=hits[i-1];const auto& a=hits[i-2];
        const bool allSingle=(countKeys(a.keys)+countKeys(b.keys)+width)==3.;
        const bool samePulse=std::abs(std::log2(h.gap/b.gap))<.18;
        const double stream=allSingle && samePulse && !(h.keys&b.keys) ? 1.:0.;
        const double explained=std::max({grip,split,repeated/width,stream});
        auto& bin=bins[size_t(h.t/v47::motorStep)];
        bin[0]+=candidate;bin[1]+=candidate*(1.-explained);
    }
    const auto dose=[&](int axis) {
        const auto a=v47::summarizeMotor(bins,axis);
        return .18*a[0]+.5*a[1]+.32*a[2];
    };
    coupled=dose(2);
    const double total=dose(0);
    return total>0.?std::clamp(dose(1)/total,0.,1.):0.;
}
template<class Frames,class Notes>
Motion measureMotion(const Frames& frames,const Notes& notes) {
    Motion out;
    if(frames.empty())return out;
    out.length=frames.back().t;
    std::vector<MotionRow> bins(size_t(out.length/binSeconds)+1);
    std::array<double,7> last;last.fill(-1e6);
    unsigned priorGrip=0;double priorKeys=-1e6;
    size_t left=0,right=0;
    for(size_t i=0;i<frames.size();++i) {
        const auto& f=frames[i];const unsigned keys=f.keys&127u;
        auto& row=bins[size_t(f.t/binSeconds)];
        if(keys) {
            const int n=countKeys(keys);
            row[KeyHeads]+=n;
            const double sides=.5*(std::max(countKeys(keys&7),countKeys(keys&120))+
                                    std::max(countKeys(keys&15),countKeys(keys&112)));
            row[BusyHand]+=sides;
            double repeated=0.;
            for(int k=0;k<7;++k)if(keys&(1u<<k)){
                const double reuse=taper(f.t-last[k],.24);
                repeated+=reuse*reuse;
                row[FreshKeys]+=1.-reuse;
                last[k]=f.t;
            }
            row[Retaps]+=repeated;
            if(countKeys(keys)>=2 && countKeys(priorGrip)>=2 && (keys&priorGrip) && (keys^priorGrip))
                row[GripChanges]+=countKeys(keys&priorGrip)*countKeys(keys^priorGrip)*taper(f.t-priorKeys,.275);
            row[HeldContacts]+=countKeys(f.holds&~keys);
            priorGrip=keys;priorKeys=f.t;
        }
        if(!f.scratch)continue;
        // Look both ways. Dense keys shortly before or after the scratch can
        // occupy the same fingers even if their timestamps never coincide.
        while(left<i && frames[left].t<f.t-.25)++left;
        right=std::max(i,right);
        while(right<frames.size() && frames[right].t<=f.t+.25)++right;
        std::array<double,2> nearby{},outer{},coincident{};
        for(size_t k=left;k<right;++k){
            const auto& other=frames[k];const double dt=other.t-f.t,w=taper(dt,.25);
            const unsigned mask=other.keys&127u;
            for(size_t side=0;side<2;++side) {
                const unsigned hand=side?112u:7u,edge=side?96u:3u;
                nearby[side]+=w*(countKeys(mask&hand)+.5*countKeys(mask&8));
                outer[side]+=taper(dt,.13)*countKeys(mask&edge);
                if(k==i)coincident[side]=countKeys((mask|other.holds)&hand)+.5*countKeys((mask|other.holds)&8);
            }
        }
        row[ScratchHeads]+=1.;
        const double shared=.5*(nearby[0]+nearby[1]);
        row[MixedHands]+=std::sqrt(nearby[0]*nearby[1]);
        // A mapped key can be held by a dedicated finger. A turntable stroke
        // additionally competes with the outer keys and the return to the keys.
        row[KeyboardTogether]+=shared*(1.+.18*(coincident[0]+coincident[1]));
        row[PlatterTogether]+=.5*(nearby[0]*(1.+.45*coincident[0])+
                                 nearby[1]*(1.+.45*coincident[1]))+.75*(outer[0]+outer[1]);
    }
    double lastScratch=-1.e6,heldEnd=-1.e6;
    const double origin=notes.empty()?0.:notes.front().start;
    for(const auto& n:notes)if(n.lane==7 && n.start>heldEnd) {
        const double t=n.start-origin;
        auto& row=bins[std::min(bins.size()-1,size_t(std::max(0.,t)/binSeconds))];
        row[ScratchRepeats]+=taper(n.start-lastScratch,.38)*taper(n.start-lastScratch,.38);
        lastScratch=n.start;heldEnd=n.end;
        if(n.end<=n.start)continue;
        const double end=n.end-origin;
        const auto first=std::lower_bound(frames.begin(),frames.end(),t,[](const auto& f,double pos){return f.t<pos;});
        for(auto f=first;f!=frames.end() && f->t<=end;++f)
            bins[std::min(bins.size()-1,size_t(f->t/binSeconds))][ScratchHold]+=countKeys(f->keys);
    }
    summarizeMotion(bins,out);out.unclassified=residualTechnical(frames,out.coupled);return out;
}
}
