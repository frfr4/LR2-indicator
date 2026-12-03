#pragma once
#include "effort.hpp"

namespace chart_radar::v53::gesture {
using namespace independent;
constexpr size_t CountFeatures=80;
using Observations=std::array<std::array<double, CountFeatures>,Skills>;

// Count consecutive use of one finger even when its neighbours change.
// Timing is continuous. Brief gaps break the row run but not the finger clock.
template<class Frames> Observations observe(const Frames& frames, const Motion& hand) {
    Observations out{};
    const auto base=independent::measure(frames,hand);
    for(size_t a=0;a<Skills;++a)std::copy(base[a].begin(),base[a].end(),out[a].begin());
    struct Hit { int64_t us; unsigned mask; };
    std::vector<Hit> rows;
    for(const auto& f:frames) {
        const unsigned k=unsigned(f.keys)&127u;
        if(!k) continue;
        const int64_t us=static_cast<int64_t>(std::nearbyint(f.t*1.e6));
        if(!rows.empty() && us==rows.back().us)rows.back().mask|=k;
        else rows.push_back({us,k});
    }
    std::array<double,7> last{},gap{},chain{};
    last.fill(-1.e6);
    std::array<unsigned,7> old{};
    double prevDt=0., rapidRun=0., wave=0.;
    Effort extra;
    for(size_t i=0;i<rows.size();++i) {
        const unsigned k=rows[i].mask, p=i?rows[i-1].mask:0, q=i>1?rows[i-2].mask:0;
        const auto common=k&p, fixed=common&q;
        const double dt=i?std::max(.001,(rows[i].us-rows[i-1].us)*1.e-6):0.;
        const double t=rows[i].us*1.e-6;
        const double speed=.13/(dt+.025), linked=i?recover(dt,.26):0.;
        const auto width=countKeys(k), prev=countKeys(p), shared=countKeys(common);
        const double beat=prevDt>0.?std::min(dt,prevDt)/std::max(dt,prevDt):0.;
        const double even=beat*beat*beat;
        const double one=double(shared==0 && p), close=one*recover(dt,.088);
        rapidRun=close*(1.+rapidRun);
        const double move=one*linked*(width>=2 || prev>=2);
        wave=move*(1.+.8*wave);

        const double roll=one*speed*linked;
        double anchor=0., varied=0., repeat=0., rebound=0.;
        for(unsigned j=0;j<7;++j) {
            const unsigned bit=1u<<j;
            if(!(k&bit)){chain[j]=0.;continue;}
            const double g=std::max(.001,t-last[j]);
            const double strain=recover(g,.202)*.165/(g+.035);
            const double same=gap[j]>0.?std::min(g,gap[j])/std::max(g,gap[j]):0.;
            const double sync=same*same*same*same;
            if(old[j] && (old[j]!=k || width==1)) {
                chain[j]=(p&bit)?recover(g,.31)*(chain[j]+1.):0.;
                // A pivot in changing surrounding chords, or a single finger repeating.
                const double run=std::log1p(chain[j]);

                if((fixed&bit) || width==1) {
                    anchor=std::max(anchor,strain*run);
                    varied=std::max(varied,strain*run*double(width!=prev));
                }
                repeat=std::max(repeat,strain*sync);
                if(!(p&bit))rebound=std::max(rebound,strain*sync);
            } else chain[j]=0.;
            if(old[j])gap[j]=g;
            last[j]=t;
            old[j]=k;
        }
        const double fresh=double(countKeys(k&~p));
        const double alt=move*double((width==1)!=(prev==1));
        const double side=std::max(countKeys(k&7u),countKeys(k&112u))+.5*countKeys(k&8u);
        // TECH and CHORD retain the original independent detectors.
        Bank bank{};
        bank[Flow]={wave*speed,move*even,alt*speed,move*side,move*double(width+prev),
                    linked*fresh*double(width>=2),move*speed*even,alt*even};
        bank[Stream]={rapidRun,close*speed,close*even,roll*double(width==1),close*double(prev==1),
                      close*double(width==1&&prev==1),roll*recover(dt,.06),roll*rapidRun};
        bank[Rehit]={anchor,varied,anchor*even,anchor*anchor,repeat,rebound,repeat*anchor,
                     double(shared==1)*linked*speed*double(width==1||prev==1)};
        extra.add(dt,bank,width);
        prevDt=dt;
    }
    for(size_t a=0;a<Deck;++a)std::copy(extra.peak[a].begin(),extra.peak[a].end(),out[a].begin()+40);
    return out;
}
}
