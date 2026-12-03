#pragma once
#include "fingers.hpp"
#include <limits>

// Rate over *all* nonempty contiguous spans of the onset clock.
// With a candidate rate r, maximizing work - r*time is a running prefix
// minimum. Update r to the winning span's ratio until no span beats it.
// The startup allowance is paid once, regardless of the phrase length.
// Neither endpoints nor duration are quantized to bins.
namespace chart_radar::v53::cadence {
struct Peak {double rate=0.,start=0.,end=0.;};
struct Series {
    std::vector<std::pair<double,double>> attacks;
    void add(double t,double w) {
        if(w>0.)attacks.emplace_back(t,w);
    }
    double work() const {
        double sum=0.;
        for(const auto& a:attacks)sum+=a.second;
        return sum;
    }
    Peak maximum() const {
        constexpr double launch=8./9.; // eight 16ths at 135 BPM, a scale, not a cutoff
        Peak best{};
        for(;;) {
            double excess=0.,run=0.,begin=0.,prev=0.,work=0.;
            Peak next=best;
            for(const auto& a:attacks) {
                const double t=a.first;
                run-=best.rate*(t-prev);
                if(run<=0.){begin=t;work=run=0.;}
                run+=a.second; work+=a.second;prev=t;
                const double left=run-best.rate*launch;
                if(left>excess) {
                    next={work/((t-begin)+launch),begin,t};
                    excess=left;
                }
            }
            if(next.rate<=best.rate*(1.+1.e-12))return best;
            best=next;
        }
    }
};
// Blend peak throughput and total work in log units. Extra work never
// erases a peak. If a hit is repeated without rest, both rate and dose grow.
inline double basis(double rate,double work,size_t mode) {
    if(mode==0 || rate==0.)return rate;
    return rate*std::pow(work/rate,mode==1?.10:.24);
}
using Channels8=std::array<Series,8>;
struct Hands {
    Channels8 demand{};
    Series single,pair,density;
    double returns=0.,cycle=0.,crowding=0.,overlap=0.;
    template<class Rows> explicit Hands(const Rows& rows) {
        std::array<double,7> last{};
        last.fill(-1.);
        unsigned prev=0;
        double prior=0.;
        for(auto& row:rows) {
            const unsigned k=row.keys&127u;
            if(!k)continue;
            const double t=std::nearbyint(row.t*1.e6)*1.e-6;
            const double dt=t-prior;
            double strain=0.,tight=0.;
            const double n=countKeys(k);
            const double l=countKeys(k&7)+.5*countKeys(k&8),r=n-l;
            // Sort gaps so mirrored sums round identically.
            std::array<double,7> gaps{};
            size_t m=0;
            for(int j=0;j<7;++j)if(k&(1u<<j)) {
                if(last[j]>=0. && t>last[j])gaps[m++]=t-last[j];
                last[j]=t;
            }
            std::sort(gaps.begin(),gaps.end());
            for(auto g:gaps)if(g>0.) {
                const double relative=.285/(g+.035);
                strain+=std::pow(relative,1.13);
                tight+=4.*std::max(0.,relative-1.);
            }
            demand[0].add(t,n);
            demand[1].add(t,std::max(l,r));
            demand[2].add(t,strain);
            demand[3].add(t,tight);
            demand[4].add(t,n*(n-1.));
            demand[5].add(t,std::max(0.,l-1.)+std::max(0.,r-1.));
            if(prev && dt>0.) {
                const int shared=countKeys(prev&k),change=countKeys(prev^k);
                const double continuity=independent::recover(dt,.38);
                const double speed=.15/(dt+.035);
                demand[6].add(t,shared*continuity*.25/(dt+.015));
                demand[7].add(t,change*continuity*.20/(dt+.015));
                const double burden=continuity*speed;
                const double width=.5*(n+countKeys(prev));
                if(shared) {
                    double weight=continuity*std::sqrt(shared);
                    returns+=weight;cycle+=weight*dt;crowding+=weight*width;
                    overlap+=weight*(shared>=2);
                    // A synchronized return is a grip. Only a single returning
                    // finger bears the full independent acceleration cost.
                    if(shared==1)single.add(t,burden*std::sqrt(1.+.12*change));
                    if(n>=2 && countKeys(prev)>=2)
                        pair.add(t,burden*std::sqrt(.5*shared+.055*change));
                }
                density.add(t,n);
            }
            prior=t;prev=k;
        }
    }
};

template<class Frames> std::array<double,11> platter(const Frames& frames,double held) {
    std::array<Series,5> demand{};
    size_t left=0;
    double last=-100.;
    for(size_t i=0;i<frames.size();++i)if(frames[i].scratch) {
        const double t=frames[i].t;
        while(left<i && frames[left].t<t-.25)++left;
        double nearKeys[2]{},outer[2]{},together[2]{};
        for(size_t j=left;j<frames.size() && frames[j].t<=t+.25;++j) {
            const double g=frames[j].t-t;
            const unsigned k=frames[j].keys&127;
            for(int side:{0,1}) {
                const double hand=countKeys(k&(side?112u:7u))+.5*countKeys(k&8);
                nearKeys[side]+=taper(g,.25)*hand;
                outer[side]+=taper(g,.13)*countKeys(k&(side?96u:3u));
                if(i==j)together[side]=hand;
            }
        }
        const double reuse=taper(t-last,.38);
        demand[0].add(t,1.);
        demand[1].add(t,reuse*reuse);
        demand[2].add(t,.5*(nearKeys[0]+nearKeys[1])*(1.+.18*(together[0]+together[1])));
        demand[3].add(t,.5*(nearKeys[0]*(1.+.45*together[0])+nearKeys[1]*(1.+.45*together[1]))+.75*(outer[0]+outer[1]));
        demand[4].add(t,std::sqrt(nearKeys[0]*nearKeys[1]));
        last=t;
    }
    std::array<double,11> out{};
    for(size_t i=0;i<5;++i)out[i]=demand[i].maximum().rate;
    out[5]=held;
    for(size_t i=0;i<5;++i)out[6+i]=demand[i].work();
    return out;
}
}

namespace chart_radar::v53::cadence {
// A held turntable can overlap many key onsets. Only the live decoder has
// release times. Do not extrapolate the tail from the next scratch head.
template<class Frames,class Notes,class Output=Motion> Output live(const Frames& frames,const Notes& notes) {
    Output m{};
    if(notes.empty())return m;
    Series overlap;
    size_t i=0;
    const double origin=notes.front().start;
    double until=-1.e6;
    for(const auto& note:notes)if(note.lane==7 && note.end>note.start) {
        while(i<frames.size() && frames[i].t<note.start-origin)++i;
        until=std::max(until,note.end-origin);
        while(i<frames.size() && frames[i].t<=until) {
            overlap.add(frames[i].t,countKeys(frames[i].keys&127u));++i;
        }
    }
    m.holdRate=overlap.maximum().rate;
    return m;
}
}
