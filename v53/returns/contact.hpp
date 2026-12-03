#pragma once
#include "open_n.hpp"

namespace chart_radar::v53::returns_o {
using namespace independent;
using field::Reading;
using field::Observations;
using field::Unit;
using field::Risk;
using fingers::Results;

// The recognition window for a stop is q,p,k,next in field::phrases.
// Here the same keyboard clock measures simultaneous returns and pivots.
// In a pivot only one finger comes back. It can remain the anchor for
// several strokes or pass that role to another digit on the next attack.
struct Contact {
    unsigned prior=0,prev=0;
    std::array<fingers::Groups,7> groups{};
    double stops=0.,skips=0.;
    double last=-100.,older=-100.;
    double broad=0.,movement=0.;
    std::array<double,3> rolling{},peak{};
    void strike(double now,unsigned k) {
        const auto shared=prev&k;
        const int n=countKeys(shared),a=countKeys(k),b=countKeys(prev);
        const double dt=std::max(.001,now-last);
        const double carry=recover(dt,.265);
        // A stop shared by several lanes does not create several
        // independent JACK transitions. Accumulate the squared per-lane
        // impulses before taking the root, removing the cross terms.
        for(int i=0;i<7;++i)if(k&(1u<<i)) {
            auto& lane=groups[i];
            const double g=std::max(.001,now-lane.last);
            lane.strike(now,(shared&(1u<<i)) || (g<.16 && g<1.4*lane.step),std::max(.04,dt));
            if(k==prev && a>=2)continue;
            stops+=lane.surprise*lane.surprise;
            skips+=lane.skip*lane.skip;
        }
        double force=0.;
        if(n && a>=2 && b>=2) {
            const int changed=countKeys(k^prev);
            const double link=recover(last-older,.21);
            const double held=(prior&shared)?link:0.;
            const double rotate=(prior&prev) && !(prior&shared)?link:0.;
            const double shape=n>=2?1.:1.-.27*held-.10*rotate;
            // A synchronized pair is one grip. Extra fingers and selective
            // releases increase the work even when the row rate is constant.
            const double width=n>=2?std::pow(.5*n,.25):std::sqrt(.85*shape);
            force=carry*.135/(dt+.035)*width*std::sqrt(1.+.045*changed);
            if(changed) {
                if(a+b>=6) {
                    const double change=recover(dt,.24)*(a+b)*shape;
                    broad+=change*change;
                }
                if(a+b>=5) {
                    const double change=recover(dt,.22)*.14/(dt+.035)*changed*shape;
                    movement+=change*change;
                }
            }
        }
        constexpr double tau[]={.38,2.8,17.};
        for(size_t i=0;i<3;++i) {
            rolling[i]=rolling[i]*std::exp(-dt/tau[i])+force;
            peak[i]=std::max(peak[i],rolling[i]/tau[i]);
        }
        prior=prev;prev=k;older=last;last=now;
    }
    void apply(Reading& grip,Reading& jack) const {
        // F/G features use 5 statistics per channel. 88,93 are the L2
        // norms of group-change and omission. 183 is the broad grip dose.
        jack[88]=std::sqrt(stops);
        jack[93]=std::sqrt(skips);
        grip[183]=std::sqrt(broad);
        grip[together::Movement]=std::sqrt(movement);
        std::copy(peak.begin(),peak.end(),grip.begin());
    }
};
template<class Frames> Contact contacts(const Frames& frames) {
    Contact out;
    int64_t last=0;
    unsigned mask=0;
    for(const auto& row:frames)if(unsigned k=row.keys&127u) {
        const auto t=static_cast<int64_t>(std::nearbyint(row.t*1.e6));
        if(mask && t!=last) {out.strike(last*1.e-6,mask);mask=0;}
        last=t;mask|=k;
    }
    if(mask)out.strike(last*1.e-6,mask);
    return out;
}

// Some chords are written as several distinct fingers a few milliseconds
// apart. Compare the gaps to the surrounding pulse. The second largest
// preceding gap ignores a single long rest. Never merge a repeated key.
// Pure rolls have no short subdivision relative to that pulse.
template<class Frames>
std::vector<fingers::RowHit> prepared(const Frames& keys,double* support=nullptr) {
    auto rows=transfer::gestures(keys,false);
    std::array<double,8> gaps{};
    size_t used=0;
    double confidence=0.;
    double last=0.,pulse=0.;
    for(size_t i=0;i<rows.size();++i) {
        const auto row=rows[i];
        const double gap=row.t-last;
        if(i) {
            auto sorted=gaps;
            std::sort(sorted.begin(),sorted.end());
            pulse=sorted[6];
            gaps[(i-1)%gaps.size()]=gap;
        }
        const bool split=used && gap<=.18*pulse &&
                         row.t-rows[used-1].t<=.42*pulse &&
                         !(rows[used-1].keys&row.keys);
        if(split) {
            rows[used-1].keys|=row.keys;
            confidence+=recover(gap,.018);
        }
        else rows[used++]=row;
        last=row.t;
    }
    if(support)*support=used==rows.size()?0.:confidence/double(rows.size()-used);
    rows.resize(used);
    return rows;
}
template<class Frames,class All>
Observations observe(const Frames& keys,const Motion& motion,const All& full,double total) {
    auto out=open_n::observe(keys,motion,full,total);
    double support=0.;
    const auto strokes=prepared(keys,&support);
    const auto clock=transfer::gestures(keys,false);
    if(clock.size()!=transfer::gestures(keys,true).size()) {
        auto raw=together::observe(clock,motion,full);
        transfer::interrupted(raw,clock);
        for(auto a:{Rehit,Grip})
            std::copy(raw[a].begin(),raw[a].end(),out[a].begin());
    }
    contacts(clock).apply(out[Grip],out[Rehit]);
    if(support>0.) {
        auto grouped=together::observe(strokes,motion,full);
        transfer::interrupted(grouped,strokes);
        field::Reading grip{},jack{};
        std::copy(grouped[Grip].begin(),grouped[Grip].end(),grip.begin());
        std::copy(grouped[Rehit].begin(),grouped[Rehit].end(),jack.begin());
        contacts(strokes).apply(grip,jack);
        for(size_t j=0;j<together::CountFeatures;++j) {
            out[Grip][j]+=support*(grip[j]-out[Grip][j]);
            out[Rehit][j]+=support*(jack[j]-out[Rehit][j]);
        }
    }
    return out;
}

inline double points(size_t a,const Reading& x) {
    if(a!=Rehit && a!=Grip)return open_n::points(a,x);
    const double raw=open_n::motor(a,x);
    const double base=open_n::specific(a,x,open_n::motorMap(raw));
    const double p=open_n::pressure(x);
    const double risk=std::exp(transfer::headerSlope*x[Risk]);
    // Price the four-onset stop once. Remove N's partial credit before
    // interpolating between direct work and corroborating hand pressure.
    auto direct=x;
    if(a==Rehit)direct[field::Gesture]=0.;
    double fit=open_n::core(a,direct,base,p);
    if(a==Rehit) {
        const double evidence=together::response(x[field::Gesture],11.,8)*together::response(raw,430.,6);
        fit+=evidence*(1.6*std::max(0.,std::sqrt(p*fit)-fit)+.043*fit);
    }
    namespace ref=range_m::anchor;
    const double rate=range_m::rate(a,x);
    const double repeat=ref::points*std::sqrt(.5*rate)*together::response(rate,1.,2);
    const double ratio=std::sqrt(raw/ref::motor*p/ref::pressure);
    // A large unrelated burst is weak evidence about this movement.
    // The geometric mean retains the uncapped effort of the action.
    const double intensity=std::sqrt(raw*ref::points*std::pow(ratio,1.65));
    return open_n::cents(x[Unit]*std::max(fit,std::max(intensity,repeat)*risk));
}
inline Results score(const Observations& x) {
    Results out{};
    for(size_t a=0;a<Skills;++a)out[a]=points(a,x[a]);
    return out;
}
}
