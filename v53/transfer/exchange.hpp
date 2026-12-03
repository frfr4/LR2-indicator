#pragma once
#include "together.hpp"

namespace chart_radar::v53::transfer {
using namespace independent;
constexpr size_t Begin=together::CountFeatures;
constexpr size_t CountFeatures=Begin+40;
using Reading=std::array<double,CountFeatures>;
using Observations=std::array<Reading,Skills>;

struct Cycle {
    double time=-100.,previousGap=0.,chain=0.;
    unsigned mask=0;
};
inline double accord(double a,double b) {
    if(a<=0. || b<=0.)return 0.;
    const double e=std::log(a/b);
    return std::exp(-24.*e*e);
}

// An intervening note on a different finger need not release the first
// finger from its pulse. Look for shared shapes and for changes of duty.
template<class Frames> void keys(Observations& out,const Frames& frames) {
    Cycle digit[7];
    Effort sums;
    double last=-100.,older=-100.;
    unsigned prev=0,prev2=0;
    for(const auto& f:frames) {
        unsigned k=unsigned(f.keys)&127;
        if(!k)continue;
        const double now=std::nearbyint(f.t*1.e6)*1.e-6;
        const double dt=std::max(.001,now-last),period=std::max(.001,now-older);
        int n=countKeys(k),m=countKeys(prev);
        const double pace=recover(dt,.21)*.14/(.035+dt);
        const unsigned across=k&prev2&~prev, kept=k&prev,other=prev&prev2;
        const unsigned switcher=kept&~prev2;
        Bank b{};
        for(int j=0;j<7;++j)if(k&(1u<<j)) {
            Cycle& q=digit[j];
            double gap=std::max(.001,now-q.time);
            double link=recover(gap,.26),regular=accord(gap,q.previousGap);
            double speed=link*.18/(.04+gap);
            double change=accord(gap,1.5*q.previousGap)+accord(1.5*gap,q.previousGap);
            const int swap=countKeys(k^q.mask);
            q.chain=link*(1.+.8*q.chain);
            double intensity=speed*std::log1p(q.chain);
            if(q.mask) {
                b[Rehit][0]+=intensity*change*swap;
                b[Rehit][1]+=intensity*regular*double(swap>0);
                b[Rehit][2]+=intensity*change*double((k&q.mask)==(1u<<j));
                if(across&(1u<<j)) {
                    double alternation=accord(dt,period-dt);
                    b[Rehit][3]+=intensity*alternation*double(swap>0);
                    b[Rehit][4]+=intensity*alternation*change;
                    b[Rehit][5]+=intensity*alternation*regular*double(countKeys(across)==1);
                    b[Grip][0]+=intensity*alternation*double(countKeys(across)>=2)*swap;
                    b[Grip][1]+=intensity*alternation*double(countKeys(across)>=2);
                }
                q.previousGap=gap;
            }
            q.time=now;q.mask=k;
        }
        if(n>=2 && m>=2 && kept) {
            double wide=std::sqrt(double((n-1)*(m-1)));
            b[Grip][2]=pace*wide*countKeys(kept);
            b[Grip][3]=pace*wide*countKeys(switcher)*countKeys(other&~k);
            b[Grip][4]=pace*wide*countKeys(kept)*countKeys(k^prev);
            b[Grip][5]=pace*wide*double(bool(other)&&!(kept&prev2));
            b[Grip][6]=pace*std::sqrt(double(n*m))*double(countKeys(kept)==1);
        }
        if(!kept && prev) {
            b[Flow][0]=pace*std::sqrt(double(n*m));
            b[Flow][1]=pace*double(n>=2 && m>=2);
            b[Flow][2]=pace*countKeys(k^prev2)*double(n>=2 && m>=2);
        }
        sums.add(dt,b,n);
        prev2=prev;prev=k;older=last;last=now;
    }
    for(size_t a=0;a<Deck;++a)
        std::copy(sums.peak[a].begin(),sums.peak[a].end(),out[a].begin()+Begin);
}

// A scratch uses a dedicated digit on a keyboard. On a controller, reaching
// and returning to the outer keys also occupies the wrist. Evaluate both
// platter sides and both allocations of the central key symmetrically.
template<class All> void overlap(Reading& out,const All& frames) {
    Effort sums;
    double last=-100.,interval=0.,seen=0.;
    double previous[7]={-100.,-100.,-100.,-100.,-100.,-100.,-100.};
    unsigned lastMask=0;
    for(size_t p=0;p<frames.size();++p) {
        const auto& f=frames[p];
        unsigned k=unsigned(f.keys)&127;
        if(!k && !f.scratch)continue;
        const double now=std::nearbyint(f.t*1.e6)*1.e-6;
        Bank b{};
        if(f.scratch) {
            const double gap=std::max(.001,now-last);
            double before[7]={},after[7]={},sync[7]={};
            unsigned found=0;
            for(size_t q=p+1;q<frames.size() && found!=127;++q) {
                const auto& g=frames[q];
                double dt=std::nearbyint(g.t*1.e6)*1.e-6-now;
                if(dt>=.6)break;
                unsigned fresh=unsigned(g.keys)&127&~found;
                for(int j=0;j<7;++j)if(fresh&(1u<<j))after[j]=recover(dt,.155);
                found|=fresh;
            }
            double clock=0.,phase=0.;
            for(int j=0;j<7;++j) {
                before[j]=recover(now-previous[j],.155);
                sync[j]=double(bool(k&(1u<<j)));
                if(sync[j]) {
                    double lag=now-previous[j];
                    phase+=accord(gap,1.5*lag)*recover(lag,.24);
                    clock+=accord(gap,lag)*recover(lag,.24);
                }
            }
            double tempo=recover(gap,.35)*.2/(gap+.055);
            double change=interval>0.?recover(interval,.44)*std::abs(gap-interval)/std::max(gap,interval):0.;
            double keyboard=0.,platter=0.,returning=0.,cross=0.;
            for(unsigned mask:{7u,15u,112u,120u}) {
                double in=0.,away=0.,at=0.,reach=0.,again=0.;
                for(int j=0;j<7;++j)if(mask&(1u<<j)) {
                    in+=before[j];away+=after[j];at+=sync[j];
                    reach+=((j<2 || j>4)?1.:.35)*(before[j]+sync[j]+after[j]);
                    again+=before[j]*after[j]*(1.+sync[j]);
                }
                const double busy=std::sqrt((in+at)*(away+at));
                keyboard+=.25*busy;
                platter+=.25*busy*reach;
                returning+=.25*again;
                cross+=.25*busy*countKeys((lastMask^k)&mask);
            }
            auto& s=b[Deck];
            s[0]=keyboard;
            s[1]=platter;
            s[2]=tempo*keyboard;
            s[3]=tempo*platter;
            s[4]=change*tempo*cross;
            s[5]=phase;
            s[6]=clock;
            s[7]=returning*(1.+tempo);
            if(last>=0.)interval=gap;
            last=now;lastMask=k;
        }
        for(int j=0;j<7;++j)if(k&(1u<<j))previous[j]=now;
        sums.add(std::max(.0,now-seen),b,countKeys(k)+double(bool(f.scratch)));
        seen=now;
    }
    std::copy(sums.peak[Deck].begin(),sums.peak[Deck].end(),out.begin()+Begin);
}

template<class Frames,class All>
Observations observe(const Frames& frames,const Motion& motion,const All& full) {
    auto base=together::observe(frames,motion,full);
    Observations out{};
    for(size_t a=0;a<Skills;++a)std::copy(base[a].begin(),base[a].end(),out[a].begin());
    keys(out,frames);
    overlap(out[Deck],full);
    return out;
}
}
