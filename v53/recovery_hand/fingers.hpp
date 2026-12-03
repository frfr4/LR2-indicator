#pragma once
#include "gesture.hpp"

namespace chart_radar::v53::fingers {
using namespace independent;
struct RowHit { double t; unsigned keys; };

// Use alternative realizations rather than assigning a permanent finger to lane 1.
// Digits 0..3 are thumb to ring. The other hand is addressed in reverse lane order.
struct Fingering {
    unsigned prior=0, earlier=0;
    double last=-100., interval=0.;
    struct Change {
        double opposition=0., split=0., pivot=0., roll=0., uneven=0., rush=0.;
        void add(const Change& x) {
            opposition+=x.opposition; split+=x.split; pivot+=x.pivot;
            roll+=x.roll; uneven+=x.uneven; rush+=x.rush;
        }
    };
    Change strike(double now, unsigned next) {
        Change result;
        if (!next) return result; // the other hand can strike in between
        const auto off=prior&~next, on=next&~prior, held=next&prior;
        const double gap=std::max(.001,now-last);
        const double speed=recover(gap,.24)*.14/(gap+.04);
        const double timing=interval>0.?1.-std::min(gap,interval)/std::max(gap,interval):0.;
        const auto opposite=[&](unsigned x,unsigned y){return ((off&x)&&(on&y))||((on&x)&&(off&y));};
        // Alternating neighbours are harder to separate than moving together.
        const double adjacent=opposite(4,8)+.55*opposite(2,4)+.2*opposite(1,2);
        const bool middle=((off&10)==10 && (on&4)) || ((on&10)==10 && (off&4));
        const bool index=((off&5)==5 && (on&2)) || ((on&5)==5 && (off&2));
        const double inside=double(middle)+.5*index;
        const double repeating=(next==earlier && interval>0.)?recover(interval,.24):0.;
        result.opposition=speed*adjacent;
        result.split=speed*inside*(1.+repeating);
        result.pivot=speed*double(held!=0 && off && on)*(1.+adjacent);
        result.roll=speed*double(off && on && !held && countKeys(next)==1 && countKeys(prior)==1);
        result.uneven=timing*speed*recover(interval,.29)*double(prior!=next && interval>0.);
        result.rush=speed*double(prior!=next);
        earlier=prior; prior=next; interval=last>=0.?gap:0.; last=now;
        return result;
    }
};

struct Layout {
    Fingering left,right;
    // Examples: ring-middle-index | thumb-index-middle-ring (keyboard),
    // thumb-middle-index | index-thumb-middle-ring (1048), plus mirrors.
    Fingering::Change play(double now,unsigned mask,bool controller,bool mirror) {
        const unsigned keyboard[]={8,4,2,1,2,4,8};
        const unsigned fixed[]={1,4,2,2,1,4,8};
        unsigned a=0,b=0;
        for(unsigned j=0;j<7;++j)if(mask&(1u<<(mirror?6-j:j)))
            (j<3?a:b)|=controller?fixed[j]:keyboard[j];
        auto change=left.strike(now,a);
        change.add(right.strike(now,b));
        return change;
    }
};

// A run is counted on its own lane, even when other notes subdivide the beat.
// A single attack between two bursts is a complete group of length one.
struct Groups {
    double last=-100., gap=0., previousEnd=-100., step=0.;
    unsigned length=0, previous=0, before=0;
    double surprise=0., skip=0.;
    double strike(double now, bool continues, double grid) {
        const double dt=std::max(.001,now-last);
        const double unit=std::max(.025,step>0.?step:grid);
        surprise=skip=0.;
        const bool linked=continues && dt<.32 && dt<1.65*unit;
        if(!linked) {
            if(length && previous && (length>1 || previous>1)) {
                const double change=std::abs(std::log(double(length)/previous));
                const double uncommon=before==length?.45:1.;
                surprise=uncommon*change*recover(dt,.48)*recover(last-previousEnd,1.45);
            }
            if(length>1 || previous>1)
                skip=recover(dt,.45)*std::exp(-std::abs(dt/unit-2.));
            before=previous; previous=length; previousEnd=last;
            if(dt>1.5) { before=previous=0; step=0.; }
            length=1;
        } else {
            ++length;
            step=step>0.?.72*step+.28*dt:dt;
        }
        const double disruption=gap>0.?recover(std::max(dt,gap),.32)*
            std::abs(dt-gap)/std::max(dt,gap):0.;
        if(last>=0.)gap=dt;
        last=now;
        return disruption;
    }
};

constexpr size_t CountFeatures=160;
using Observations=std::array<std::array<double,CountFeatures>,Skills>;

template<class Frames> Observations observe(const Frames& frames,const Motion& motion) {
    std::vector<RowHit> rows;
    for(const auto& f:frames) {
        const unsigned k=unsigned(f.keys)&127;
        if(!k)continue;
        const auto us=static_cast<int64_t>(std::nearbyint(f.t*1.e6));
        rows.push_back({double(us)*1.e-6,k});
    }
    Observations out{};
    const auto base=gesture::observe(rows,motion);
    for(size_t a=0;a<Skills;++a)std::copy(base[a].begin(),base[a].end(),out[a].begin());
    std::array<Layout,4> maps{};
    std::array<Groups,7> fingers{};
    std::array<double,7> busy{};
    Effort extra, context;
    double handTime[2]={-100.,-100.}, handGap[2]={};
    double pulse=0., prevGap=0., phase=0., priorPhase=0., sweep=0.;
    for(size_t i=0;i<rows.size();++i) {
        const auto k=rows[i].keys,p=i?rows[i-1].keys:0u,q=i>1?rows[i-2].keys:0u;
        const double now=rows[i].t,dt=i?std::max(.001,now-rows[i-1].t):0.;
        const auto width=countKeys(k), old=countKeys(p), shared=countKeys(p&k);
        const double near=i?recover(dt,.24):0.;
        const double pace=near*.135/(dt+.04);
        const double even=prevGap>0.?std::min(dt,prevGap)/std::max(dt,prevGap):0.;
        const double line=near*double(!shared && (width>=2 || old>=2));
        const double shortStep=near*recover(dt,.078)*(1.-recover(dt,.017));
        const double cut=pulse>0.?std::max(0.,1.-dt/pulse):0.;
        sweep=shortStep*(1.+.85*sweep);
        Fingering::Change h[2];
        for(unsigned j=0;j<4;++j)h[j/2].add(maps[j].play(now,k,j>=2,j%2));
        const double middle=h[0].split+h[1].split;
        const double opposite=h[0].opposition+h[1].opposition;
        const double release=h[0].pivot+h[1].pivot;
        const double roll=h[0].roll+h[1].roll;
        const double uneven=h[0].uneven+h[1].uneven;
        const double rush=h[0].rush+h[1].rush;
        const double left=countKeys(k&7)+.5*countKeys(k&8), right=width-left;
        const double direction=(left-right)/width;
        const double sync=double(left>0 && right>0);
        const double switchHand=std::abs(direction-phase);
        double offbeat=near*std::abs(phase-direction)*std::abs(phase-priorPhase)*(1.-even);
        // A steady global pulse can conceal a drifting accent in one hand.
        for(unsigned side=0;side<2;++side) {
            if(!(k&(side?112u:7u)))continue;
            double gap=now-handTime[side], oldGap=handGap[side];
            if(oldGap>0. && gap>.0)
                offbeat+=near*recover(std::max(gap,oldGap),.55)*
                         (1.-std::min(gap,oldGap)/std::max(gap,oldGap));
            if(handTime[side]>=0.)handGap[side]=gap;
            handTime[side]=now;
        }
        double change=0., omitted=0., jack=0., irregular=0., load=0., reuse=0., held=0.;
        for(unsigned j=0;j<7;++j) {
            busy[j]*=std::exp(-dt/.21);
            if(!(k&(1u<<j)))continue;
            auto& f=fingers[j];
            const double g=std::max(.001,now-f.last);
            const double cost=recover(g,.22)*.16/(g+.04);
            const bool direct=p&(1u<<j);
            const double trouble=f.strike(now,direct || (g<.16 && g<1.4*f.step),std::max(.04,dt));
            reuse+=cost;
            load+=busy[j];
            busy[j]+=1.;
            // Repeating an intact multikey shape is a grip event.
            if(width>=2 && k==p) continue;
            change+=f.surprise; omitted+=f.skip;
            irregular+=cost*trouble;
            if(direct && shared==1) {
                jack+=cost*std::log1p(f.length);
                if(q&(1u<<j)) held+=cost;
            }
        }
        const double chords=near*double(width>=2 && old>=2 && shared);
        const double turn=chords*double((p&q) && !(p&q&k));
        const double stagger=pace*double(!shared)*(1.-recover(dt,.018));
        Bank bank{};
        bank[Flow]={line*opposite,line*middle,line*sync,line*switchHand,line*rush,
                    line*even*even*width,line*(1.-shortStep)*width,line*double(width!=old)};
        bank[Coordination]={middle,opposite,release,uneven,offbeat,change,omitted,irregular};
        bank[Stream]={stagger*cut,stagger*shortStep,sweep,shortStep*roll,shortStep*switchHand,
                      shortStep*opposite,shortStep*even,shortStep*double(width!=old)};
        bank[Rehit]={jack,change,omitted,irregular,held*opposite,jack*uneven,jack*(width==1),held*release};
        bank[Grip]={turn,turn*width,chords*release,chords*opposite,chords*sync,
                    chords*double(shared>1),chords*double(width==old),chords*double(k!=p)*shared};
        extra.add(dt,bank,width);
        // Keyboard-only physical workload; no values from another radar axis.
        Bank effort{};
        effort[0]={double(width),std::max(left,right),reuse,load,opposite+middle,
                   rush,uneven+irregular,near*countKeys(k^p)};
        context.add(dt,effort,width);
        if(i) {pulse=pulse>0.?.85*pulse+.15*std::min(dt,.35):std::min(dt,.35); prevGap=dt;}
        priorPhase=phase;phase=direction;
    }
    for(size_t a=0;a<Deck;++a) {
        std::copy(extra.peak[a].begin(),extra.peak[a].end(),out[a].begin()+80);
        std::copy(context.peak[0].begin(),context.peak[0].end(),out[a].begin()+120);
    }
    return out;
}
}
