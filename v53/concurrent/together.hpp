#pragma once
#include "fingers.hpp"

namespace chart_radar::v53::together {
using namespace independent;
using fingers::RowHit;
constexpr size_t CountFeatures=fingers::CountFeatures+80;
using Observations=std::array<std::array<double,CountFeatures>,Skills>;

inline double change(double a,double b) {
    return a>0. && b>0.?std::abs(a-b)/std::max(a,b):0.;
}

// Keep real timestamps on the turntable clock. Model a simultaneous press
// and its approach/release from either side. A held key is not an attack.
template<class Frames> void scratch(Observations& out,const Frames& all) {
    Effort pressure;
    double prior=-100.,keyAt=-100.,lastRow=-100.,previousGap=0.;
    double last[7]={-100.,-100.,-100.,-100.,-100.,-100.,-100.};
    double chain=0.,pending=0.,pace=0.;
    unsigned hand=0,contact=0;
    for(const auto& row:all) {
        unsigned k=unsigned(row.keys)&127;
        if(!row.scratch && !k)continue;
        double now=std::nearbyint(row.t*1.e6)*1.e-6;
        double ds=std::max(.001,now-prior),dt=std::max(.001,now-lastRow);
        Bank b{};
        auto& v=b[Deck];
        if(k && pending>0.) {
            // Re-engage the fingers after turning, even on the other side.
            double leave=recover(ds,.145);
            v[6]=leave*pending*(countKeys(contact&k&119)+.25*countKeys((k^contact)&119));
            pending=0.;
        }
        pace=pace*std::exp(-dt/.48);
        if(row.scratch) {
            double speed=recover(ds,.34)*.2/(.04+ds);
            double before=recover(now-keyAt,.152);
            double unsteady=change(ds,previousGap)*recover(previousGap,.45);
            double keyRepeat=0.,spread=0.,swap=0.;
            for(unsigned side:{7u,112u}) {
                auto a=k&side,h=hand&side;
                spread+=countKeys(a)*countKeys(a);
                swap+=double(a && h)*countKeys(a^h);
            }
            for(int j=0;j<7;++j)if(k&(1u<<j)) {
                double gap=now-last[j];
                keyRepeat+=recover(gap,.16)*.14/(gap+.035);
            }
            chain=recover(ds,.26)*(1.+.72*chain);
            v[0]=speed*keyRepeat;
            v[1]=speed*before*swap;
            v[2]=chain*unsteady*(1.+.25*spread);
            v[3]=speed*speed*(1.+spread)*double(k!=0);
            v[4]=before*pace*(1.+unsteady)*speed;
            v[5]=speed*double(!k)*(1.+before*countKeys(hand));
            v[7]=unsteady*before*countKeys(k^hand);
            pending=speed;
            contact=k;
            if(prior>=0.)previousGap=ds;
            prior=now;
        }
        if(k) {
            for(int j=0;j<7;++j)if(k&(1u<<j))last[j]=now;
            hand=k;keyAt=now;
            pace+=countKeys(k);
        }
        pressure.add(dt,b,countKeys(k)+double(bool(row.scratch)));
        lastRow=now;
    }
    std::copy(pressure.peak[Deck].begin(),pressure.peak[Deck].end(),out[Deck].begin()+200);
}

inline void keyboardPressure(Observations& out,const std::vector<RowHit>& rows) {
    struct Lane {double time=-100.,gap=0.,repeat=0.;unsigned shape=0;};
    Lane finger[7];
    unsigned prev=0,wide=0,older=0;
    double beat=0.,wideAt=-100.,prior=-100.,train=0.,lastStep=0.;
    Effort pressure;
    for(const auto& row:rows) {
        double t=row.t,dt=std::max(.001,t-prior);
        unsigned k=row.keys, common=k&prev;
        int n=countKeys(k),m=countKeys(prev),w=countKeys(wide);
        const double rate=recover(dt,.24)*.135/(.04+dt);
        double local=0.,repeat=0.,jack=0.,cross=0.,varied=0.,cycle=0.,multi=0.,isolated=0.;
        for(unsigned j=0;j<7;++j)if(k&(1u<<j)) {
            auto& f=finger[j];
            double gap=std::max(.001,t-f.time);
            double strength=recover(gap,.204)*.15/(.035+gap);
            double steady=1.-change(gap,f.gap);
            bool sameGrip=n>1 && f.shape==k;
            bool direct=prev&(1u<<j);
            bool narrow=n==1 || countKeys(f.shape)==1;
            f.repeat=recover(gap,.24)*(1.+f.repeat*.87);
            if(f.shape && !sameGrip) {
                const double req=strength*std::log1p(f.repeat);
                local+=req;
                repeat+=req*steady*steady;
                if(narrow)jack+=req;
                if(!direct) {
                    cycle+=req*steady*steady;
                    if(narrow)cross+=req;
                }
                varied+=req*change(gap,f.gap);
                if(!narrow)multi+=req;
                if(direct && (common==(1u<<j)) && (older&common))isolated+=req;
            }
            if(f.shape)f.gap=gap;
            f.time=t;f.shape=k;
        }
        const bool pair=n>=2 && w>=2 && (k&wide);
        const int share=countKeys(k&wide),extra=countKeys(k^wide);
        const double dg=t-wideAt;
        const double grip=pair?recover(dg,.245)*.18/(.045+dg):0.;
        const double moving=(n>=2 || m>=2) && !common && prev?rate:0.;
        const double shift=beat>0.?std::max(0.,1.-dt/beat):0.;
        const double flow=rate*double(!common && (n==1 || m==1));
        train=grip*(.55*std::min(1.,grip)*train+1.);
        Bank b{};
        b[Flow]={moving*n,moving*(n+m),moving*change(n,m),moving*countKeys(k^prev),
                 moving*(n>=2 && m>=2),moving*(n>=3 || m>=3),moving*(1.-change(dt,lastStep)),moving*local};
        b[Stream]={flow*shift,flow*change(dt,lastStep),flow*flow,flow*double(m==1 && n==1),
                   flow*double(n!=m),flow*change(n,m),flow*repeat,flow*shift*shift};
        b[Rehit]={local,repeat,jack,cross,varied,cycle,isolated,cycle*double(n==1)};
        b[Grip]={grip*share,grip*extra,grip*share*extra,grip*double(prev!=wide)*share,
                 grip*double(w>=3 && n>=3),train*share,grip*multi,grip*double((prev&older)&&!(common&older))*share};
        pressure.add(dt,b,n);
        if(n>=2) {wide=k;wideAt=t;}
        if(prev) {
            beat=beat>0.?.85*beat+.15*std::min(dt,.35):std::min(dt,.35);
            lastStep=dt;
        }
        older=prev;prev=k;prior=t;
    }
    for(size_t a=0;a<Deck;++a)
        std::copy(pressure.peak[a].begin(),pressure.peak[a].end(),out[a].begin()+200);
}

// The hand operating the platter may be on either side. Track changes in
// which fingers can be prepared, and which finger returns during a stroke.
template<class Frames> void occupation(Observations& out,const Frames& full) {
    struct Side {
        double time=-100.,deck=-100.,previousGap=0.,train=0.,touch=0.;
        unsigned prior=0,attached=0;
        unsigned history=0;
    } hands[2];
    double last=-100.,platter=-100.,gap=0.;
    unsigned between=0,lastCount=0;
    Effort work;
    for(const auto& row:full) {
        unsigned k=unsigned(row.keys)&127;
        if(!row.scratch && !k)continue;
        const double t=std::nearbyint(row.t*1.e6)*1.e-6;
        const double ds=std::max(.001,t-platter), dt=t-last;
        const double drive=recover(ds,.38)*.2/(ds+.04);
        const double rhythm=change(ds,gap)*recover(gap,.42);
        Bank bank{};
        auto& v=bank[Deck];
        for(int j=0;j<2;++j) {
            Side& hand=hands[j];
            unsigned side=k&(j?112u:7u);
            const double g=t-hand.time, proximity=recover(g,.16);
            const double same=countKeys(side&hand.prior);
            if(row.scratch) {
                const double join=double(side!=0)*proximity;
                const double repeated=countKeys(side&hand.attached);
                const double continuity=recover(t-hand.deck,.32);
                hand.train=continuity*(.8*hand.train+repeated);
                v[0]+=drive*hand.train*(1.+same*proximity);
                v[1]+=drive*join*same*(1.+rhythm);
                v[2]+=drive*join*countKeys(side^hand.prior)*(1.+rhythm);
                v[3]+=drive*double(!side)*proximity*countKeys(hand.prior);
                v[4]+=drive*(1.+rhythm)*countKeys(hand.history&side);
                hand.attached=side;
                hand.history=0;
                hand.deck=t;
                hand.touch=proximity*drive;
            } else if(side) {
                v[5]+=hand.touch*recover(ds,.145)*double(hand.attached==0)*countKeys(side^hand.prior);
                hand.history|=side;
                hand.touch=0.;
            }
            if(side) {hand.time=t;hand.prior=side;}
        }
        if(row.scratch) {
            v[6]=drive*rhythm*std::sqrt(1.+between);
            v[7]=drive*recover(gap,.4)*std::abs(double(between)-lastCount);
            if(platter>=0.)gap=ds;
            lastCount=between;between=0;platter=t;
        } else between+=countKeys(k);
        work.add(dt,bank,countKeys(k)+double(bool(row.scratch)));
        last=t;
    }
    std::copy(work.peak[Deck].begin(),work.peak[Deck].end(),out[Deck].begin()+240);
}

inline void interleaved(Observations& out,const std::vector<RowHit>& rows) {
    Effort work;
    double last=-100.,older=-100.;
    unsigned prev=0,second=0,third=0;
    double chain[7]={}, held[7]={};
    for(const auto& row:rows) {
        unsigned k=row.keys;
        double dt=row.t-last, interval=row.t-older;
        double speed=recover(dt,.22)*.14/(dt+.035);
        double returning=recover(interval,.215)*.18/(interval+.04);
        unsigned alternating=k&second&~prev;
        unsigned same=k&prev;
        unsigned grips=countKeys(k)>=2 && countKeys(second)>=2;
        bool moved=k!=second;
        unsigned width=countKeys(k),old=countKeys(prev);
        const double stride=double(width>=2 && old>=2 && k!=prev && same)*speed;
        Bank bank{};
        auto& j=bank[Rehit];
        auto& c=bank[Grip];
        for(int i=0;i<7;++i) {
            unsigned bit=1u<<i;
            if(!(k&bit)) {held[i]=0.;continue;}
            const bool alternates=alternating&bit;
            const bool constant=width>=2 && k==second;
            chain[i]=alternates?recover(interval,.25)*(.87*chain[i]+1.):0.;
            held[i]=(same&bit)?recover(dt,.25)*(.85*held[i]+1.):0.;
            if(alternates && !constant) {
                const double amount=std::log1p(chain[i])*returning;
                j[0]+=amount*double(countKeys(alternating)==1);
                j[1]+=amount*double(width==1 || countKeys(second)==1);
                j[2]+=amount*double(!(third&bit))*countKeys(k^second);
                j[3]+=amount*double(width==1);
                j[4]+=amount*double(old>=2 && width==1);
            }
            if((same&bit) && (k!=prev || width==1)) {
                double amount=speed*std::log1p(held[i]);
                j[5]+=amount*double(width<=2 && old<=2);
                j[6]+=amount*double(width==1 || old==1);
                j[7]+=amount*double(countKeys(same)==1 && (k&prev&second));
            }
        }
        const double rejoin=double(grips && alternating && moved)*returning;
        c[0]=rejoin*countKeys(alternating);
        c[1]=rejoin*countKeys(k^second);
        c[2]=rejoin*double(old==1)*countKeys(k^second);
        c[3]=stride*double((prev&second) && !(k&prev&second))*countKeys(k^prev);
        c[4]=stride*double(width==old);
        c[5]=stride*double(width>=3 && old>=3)*countKeys(same);
        c[6]=stride*double(countKeys(same)>=2);
        c[7]=stride*double(width+old>=5)*countKeys(k^prev);
        work.add(dt,bank,width);
        third=second;second=prev;prev=k;older=last;last=row.t;
    }
    for(auto a:{Grip,Rehit})
        std::copy(work.peak[a].begin(),work.peak[a].end(),out[a].begin()+240);
}

template<class Frames,class All> Observations observe(const Frames& frames,const Motion& motion,const All& full) {
    std::vector<RowHit> rows;
    for(const auto& f:frames) {
        unsigned k=unsigned(f.keys)&127;
        if(!k)continue;
        double t=std::nearbyint(f.t*1.e6)*1.e-6;
        rows.push_back({t,k});
    }
    const auto old=fingers::observe(rows,motion,full);
    Observations out{};
    for(size_t a=0;a<Skills;++a)std::copy(old[a].begin(),old[a].end(),out[a].begin());
    keyboardPressure(out,rows);
    scratch(out,full);
    occupation(out,full);
    interleaved(out,rows);
    return out;
}
}
