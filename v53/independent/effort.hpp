#pragma once
#include "hand53.hpp"
#include "pressure.hpp"
#include <cstdint>

namespace chart_radar::v53::independent {
// Six self-contained measurements. Each row is evaluated without reading
// the scores or the observations of any other action.
enum Skill { Flow, Coordination, Stream, Rehit, Grip, Deck, Skills };
using Row = std::array<double, 8>;
using Bank = std::array<Row, Skills>;
using Inputs = std::array<std::array<double, 40>, Skills>;

struct Effort {
    Bank quick{}, sustained{}, reserve{}, total{};
    Inputs peak{};
    double hands=0., pace=0.;
    void add(double dt, const Bank& impulse, double width) {
        const double fast=std::exp(-dt/.38), medium=std::exp(-dt/2.8), slow=std::exp(-dt/17.);
        hands=hands*medium+width/2.8;
        pace=pace*medium+1./2.8;
        for (size_t a=0; a<Skills; ++a) for (size_t k=0; k<8; ++k) {
            const double x=impulse[a][k];
            auto* p=&peak[a][5*k];
            quick[a][k]=fast*quick[a][k]+x;
            sustained[a][k]=medium*sustained[a][k]+x;
            reserve[a][k]=slow*reserve[a][k]+x;
            // Concurrent pressure matters at the action, never elsewhere.
            const double load=hands+.4*pace;
            total[a][k]+=x*x;
            // The same movement may be brief, sustained, or recur after rest.
            // Decay applies to current strain only. A later section cannot
            // erase a previous peak or dilute it by extending the chart.
            p[0]=std::max(p[0],quick[a][k]/.38);
            p[1]=std::max(p[1],sustained[a][k]/2.8);
            p[2]=std::max(p[2],reserve[a][k]/17.);
            p[3]=std::sqrt(total[a][k]);
            if(x>0.)p[4]=std::max(p[4],load*std::sqrt(sustained[a][k]/2.8));
        }
    }
};

inline double recover(double dt, double scale) {
    const double x=dt/scale;
    return 1./(1.+x*x*x*x);
}

// Use the first keyboard head as the clock origin, even if scratching starts earlier.
inline auto keyboard(const DecodedChart& chart, const RadarTempo& tempo) {
    auto bare=chart;
    bare.notes.erase(std::remove_if(bare.notes.begin(),bare.notes.end(),
        [](const Note& n){return n.lane==7;}),bare.notes.end());
    double bpm=0.;
    return v37::timeline(bare,tempo,bpm);
}

template<class Frames> Inputs measure(const Frames& frames, const Motion& hand) {
    struct Stroke { int64_t us; unsigned mask; };
    std::vector<Stroke> rows;
    for (const auto& f:frames) {
        const unsigned k=unsigned(f.keys)&127u;
        if(!k)continue;
        const int64_t us=static_cast<int64_t>(std::nearbyint(f.t*1.e6));
        if(!rows.empty() && us==rows.back().us) rows.back().mask|=k;
        else rows.push_back({us,k});
    }
    std::vector<v50::Hit> strikes;
    for(const auto& row:rows) {
        const double time=row.us*1.e-6;
        strikes.push_back({time,0.,strikes.empty()?1.:time-strikes.back().t,row.mask,0});
    }
    const auto familiar=v50::repeatedMotifs(strikes);
    Effort work;
    std::array<double,7> last{}, previous{}, run{};
    last.fill(-1.e6);
    std::array<unsigned,7> before{};
    double oldGap=0., pulse=0.;
    for(size_t i=0;i<rows.size();++i) {
        const auto& row=rows[i];
        const auto k=row.mask, prior=i?rows[i-1].mask:0u;
        const double t=row.us*1.e-6;
        const double dt=i?std::max(.001,(row.us-rows[i-1].us)*1.e-6):0.;
        const double speed=i?.135/(dt+.035):0.;
        const double carry=recover(dt,.265);
        const int width=countKeys(k), other=countKeys(prior);
        const double both=countKeys(k&prior), fresh=countKeys(k&~prior), changed=countKeys(k^prior);
        const double multi=width>=2?1.:0., disjoint=prior && !both?1.:0.;
        const double moving=disjoint*double(width>=2 || other>=2);
        const double singles=disjoint*double(width==1 && other==1);
        const double chords=(width>=2 && other>=2 && both)?1.:0.;
        const double jump=width>=2 && prior && k!=prior ? fresh:0.;
        const double change=oldGap>0. && std::abs(dt-oldGap)>2.e-6?1.-std::min(dt,oldGap)/std::max(dt,oldGap):0.;
        // Only past beats inform subdivision. A later note never relabels a hit.
        const double split=pulse>0.?std::max(0.,1.-dt/pulse):0.;
        const double shift=disjoint*split*speed;
        const double narrow=disjoint*(width==1 || other==1);
        double isolated=0., anchor=0., uneven=0., rapid=0., broken=0., solo=0., returning=0.;
        for(unsigned j=0;j<7;++j) {
            const unsigned bit=1u<<j;
            if(!(k&bit)) { run[j]=0.; continue; }
            const double gap=std::max(.001,t-last[j]);
            const double force=recover(gap,.172)*.15/(gap+.035);
            const double irregular=previous[j]>0. && std::abs(gap-previous[j])>2.e-6?recover(std::max(gap,previous[j]),.245)*
                (1.-std::min(gap,previous[j])/std::max(gap,previous[j])):0.;
            const bool same=before[j]==k && width>=2;
            const bool active=before[j] && !same;
            if(active && gap<.38) {
                const double single=(width==1 || countKeys(before[j])==1)?force:0.;
                isolated+=single;
                solo+=width==1 && before[j]==k?force*std::log1p(1.+run[j]):0.;
                rapid=std::max(rapid,force*recover(gap,.135));
                uneven=std::max(uneven,irregular*force);
                if((prior&bit) && i>=2 && (rows[i-2].mask&bit))broken+=irregular*force;
                if(prior&bit) {
                    run[j]=recover(gap,.32)*(run[j]+1.);
                    if(width!=other) anchor=std::max(anchor,force*std::log1p(run[j]));
                }
            } else run[j]=0.;
            if(before[j] && width>=2 && countKeys(before[j])>=2 && before[j]!=k && gap<.38)
                returning+=force*countKeys(before[j]^k);
            if(before[j])previous[j]=gap;
            last[j]=t;
            before[j]=k;
        }
        const double local=carry*speed;
        const double packed=std::max(countKeys(k&7u),countKeys(k&112u))+.5*countKeys(k&8u);
        Bank rowLoad{};
        rowLoad[Flow]={jump, moving*carry, moving*local, moving*width*carry,
                       jump*packed, moving*changed*local, jump*local, multi*fresh*carry*(prior!=0)};
        rowLoad[Stream]={singles*carry, singles*local, shift, shift*shift, narrow*local,
                         narrow*speed*speed*carry, shift*fresh, disjoint*change*local};
        rowLoad[Rehit]={isolated,solo,anchor,rapid,broken,isolated*isolated,
                        anchor*anchor, (both && width!=other)?rapid*carry:0.};
        // Rejoining a partially released grip counts even if only one
        // anchor was kept through the intervening strike.
        if(i>=2 && width>=2 && other==1 && both && (k&rows[i-2].mask&~prior))
            returning+=local;
        rowLoad[Grip]={chords*local,chords*both*local,chords*changed*local,returning,
                       chords*width*carry,chords*speed*local,
                       chords*(k==prior)*both*local, both && (width>=2 || other>=2)?local:0.};
        const double irregular=(k!=prior && prior)?change*carry:0.;
        // Predictable rotations alone do not imply irregular coordination.
        // A continuing finger actually changing cadence is still measurable.
        if(!familiar[i] || broken>0.)
            rowLoad[Coordination]={uneven,broken,irregular*std::abs(width-other),irregular*both,
                               irregular*changed*speed,uneven*packed,broken*local,uneven*uneven};
        work.add(dt,rowLoad,width);
        if(i) {
            oldGap=dt;
            pulse=pulse>0. ? .8*pulse+.2*std::min(dt,.4):std::min(dt,.4);
        }
    }
    // Turntable effort includes motion on its own and concurrent use of
    // mapped scratch or a physical controller. It has no write path to keys.
    size_t pos=0;
    for(auto ch:{ScratchHeads,ScratchRepeats,KeyboardTogether,PlatterTogether,MixedHands,ScratchHold})
        for(auto slot:{Max1,Max4,Max12,Top10,Dose})work.peak[Deck][pos++]=hand.signal[ch][slot];
    return work.peak;
}
}
