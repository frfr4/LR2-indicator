#pragma once
#include "repeat.hpp"

namespace chart_radar::v53::transfer {
using namespace independent;
constexpr size_t Begin=together::CountFeatures;
enum : size_t { A=Begin, B, C, D, Risk, CountFeatures };
using Reading=std::array<double,CountFeatures>;
using Observations=std::array<Reading,Skills>;

struct Cycle {
    double time=-100.,previousGap=0.;
    unsigned mask=0;
};
inline double accord(double a,double b,double precision=24.) {
    if(a<=0. || b<=0.)return 0.;
    const double e=std::log(a/b);
    return std::exp(-precision*e*e);
}

// Test several return lengths in parallel. Only matching shapes with
// comparable intervals are predictable. A changed finger still moves.
struct History {
    struct Entry { double time=-100.,gap=0.; unsigned keys=0; };
    Entry past[16]{};
    double confidence[16]{};
    int pos=0;
    double strike(double now,unsigned k) {
        if(!k)return 0.;
        const double gap=std::max(.001,now-past[(pos+15)%16].time);
        double known=0.;
        for(int i=0;i<16;++i) {
            auto& h=past[(pos+15-i)%16];
            if(!h.keys)continue;
            const double share=double(countKeys(k&h.keys))/countKeys(k|h.keys);
            const double match=share*share*(.35+.65*accord(h.gap,gap))*recover(now-h.time,2.);
            confidence[i]=match*(.56+.44*confidence[i]);
            known=std::max(known,confidence[i]);
        }
        past[pos]={now,gap,k};
        pos=(pos+1)%16;
        return known;
    }
};

inline void accumulateSquare(double& sum,double amount) { sum+=amount*amount; }

// Separate an interrupted finger pulse from a chord changing its anchor.
// The bare keyboard timeline is independent of scratch and its clock origin.
template<class Frames> void keys(Observations& out,const Frames& frames) {
    History history;
    Cycle digit[7];
    double last=-100.,older=-100.;
    unsigned prev=0,second=0;
    for(const auto& f:frames) {
        const unsigned k=unsigned(f.keys)&127;
        if(!k)continue;
        const double now=std::nearbyint(f.t*1.e6)*1.e-6;
        const double gap=std::max(.001,now-last);
        const int n=countKeys(k);
        const double known=history.strike(now,k);
        const unsigned common=k&prev;
        if(!common && prev) {
            const double pace=recover(gap,.27);
            accumulateSquare(out[Flow][A],n*known*pace);
            accumulateSquare(out[Flow][B],n*(1.-known)*pace);
        }
        if(n>=2 && countKeys(prev)>=2 && k!=prev && countKeys(common)==1) {
            const double load=accord(gap,last-older,12.)*recover(gap,.20);
            if(common&second)out[Grip][A]+=load;
            else if(second&prev)out[Grip][B]+=load;
        }
        // Two or more fingers re-strike together on one hand, but at
        // least one of them only recently joined the repeated grip.
        if(k!=prev && countKeys(common)>=2) {
            const double speed=.25*recover(gap,.20);
            for(unsigned mask:{7u,15u,112u,120u}) {
                const unsigned group=common&mask;
                if(countKeys(group)>=2)out[Grip][C]+=speed*countKeys(group&~second);
            }
        }
        double pulse=0.,identical=0.;
        for(int j=0;j<7;++j)if(k&(1u<<j)) {
            auto& q=digit[j];
            if(q.mask) {
                const double g=std::max(.001,now-q.time);
                if((k&second&~prev)&(1u<<j)) {
                    const double force=recover(g,.23)*.145/(.04+g);
                    const double aligned=accord(g,now-older)*accord(gap,last-older);
                    if(countKeys(k&second)>=2)pulse+=force*accord(g,q.previousGap)*aligned;
                    if(k==second)identical+=force*aligned;
                }
                q.previousGap=g;
            }
            q.time=now;q.mask=k;
        }
        accumulateSquare(out[Rehit][A],pulse);
        accumulateSquare(out[Rehit][B],identical);
        second=prev;prev=k;older=last;last=now;
    }
    for(auto a:{Flow,Rehit})for(auto j:{A,B})out[a][j]=std::sqrt(out[a][j]);
}

// A scratch uses a dedicated digit on a keyboard. On a controller, reaching
// and returning to the outer keys also occupies the wrist. Evaluate both
// platter sides and both allocations of the central key symmetrically.
template<class All> void overlap(Reading& out,const All& frames) {
    double last=-100.,interval=0.;
    double previous[7]={-100.,-100.,-100.,-100.,-100.,-100.,-100.};
    unsigned lastMask=0;
    for(size_t p=0;p<frames.size();++p) {
        const auto& f=frames[p];
        unsigned k=unsigned(f.keys)&127;
        if(!k && !f.scratch)continue;
        const double now=std::nearbyint(f.t*1.e6)*1.e-6;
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
            double phase=0.;
            for(int j=0;j<7;++j) {
                before[j]=recover(now-previous[j],.155);
                sync[j]=double(bool(k&(1u<<j)));
                if(sync[j]) {
                    double lag=now-previous[j];
                    phase+=accord(gap,1.5*lag)*recover(lag,.24);
                }
            }
            double tempo=recover(gap,.35)*.2/(gap+.055);
            double change=interval>0.?recover(interval,.44)*std::abs(gap-interval)/std::max(gap,interval):0.;
            double platter=0.,returning=0.,cross=0.;
            for(unsigned mask:{7u,15u,112u,120u}) {
                double in=0.,away=0.,at=0.,reach=0.,again=0.;
                for(int j=0;j<7;++j)if(mask&(1u<<j)) {
                    in+=before[j];away+=after[j];at+=sync[j];
                    reach+=((j<2 || j>4)?1.:.35)*(before[j]+sync[j]+after[j]);
                    again+=before[j]*after[j]*(1.+sync[j]);
                }
                const double busy=std::sqrt((in+at)*(away+at));
                platter+=.25*busy*reach;
                returning+=.25*again;
                cross+=.25*busy*countKeys((lastMask^k)&mask);
            }
            accumulateSquare(out[A],change*tempo*cross);
            accumulateSquare(out[B],returning*(1.+tempo));
            accumulateSquare(out[C],tempo*platter);
            accumulateSquare(out[D],phase);
            if(last>=0.)interval=gap;
            last=now;lastMask=k;
        }
        for(int j=0;j<7;++j)if(k&(1u<<j))previous[j]=now;
    }
    for(auto j:{A,B,C,D})out[j]=std::sqrt(out[j]);
}

// Extra HARD damage from the header only. The note-count component of
// the gauge must not make bare keyboard ratings depend on scratch count.
inline double logCost(double total) {
    if(!(total>0.))return 0.;
    return std::log(std::max(1.,10./std::max(1,(int(total)-80)/16)));
}

// Approximate the gesture a player can prepare as one chord. Repeated
// near-coincidences of *different* fingers provide local evidence for a
// split onset. Every candidate is measured from the FIRST note of the
// gesture. Never absorb a second hit of the same physical key.
template<class Frames>
std::vector<fingers::RowHit> gestures(const Frames& frames,bool group) {
    std::vector<fingers::RowHit> rows;
    rows.reserve(frames.size());
    double recent=0.,previousGap=1.;
    int64_t last=0,begin=0;
    unsigned prev=0;
    for(const auto& f:frames) {
        const unsigned k=unsigned(f.keys)&127;
        if(!k)continue;
        const auto now=static_cast<int64_t>(std::nearbyint(f.t*1.e6));
        if(group && prev) {
            const auto gap=now-last;
            recent*=std::exp(-gap/3.e6);
            // A roll may contain many tiny gaps within a single hand
            // motion. It supplies less independent evidence than a fresh
            // attack following enough room to prepare another grip.
            if(!(prev&k))recent+=(1.-recover(previousGap,.045))/(1.+std::pow(gap/8000.,6));
            previousGap=gap*1.e-6;
        }
        const double support=std::pow(recent,4);
        const double span=45000.*support/(support+16.);
        if(group && prev && now-begin<=span && !(rows.back().keys&k))
            rows.back().keys|=k;
        else {
            rows.push_back({now*1.e-6,k});
            begin=now;
        }
        last=now;prev=k;
    }
    return rows;
}

template<class Frames,class All>
Observations observe(const Frames& frames,const Motion& motion,const All& full,double total,bool group=true,bool smooth=true) {
    // The movement classifier sees prepared attacks. Return and platter
    // measurements retain all original microsecond timestamps.
    const auto rows=gestures(frames,group);
    auto base=together::observe(rows,motion,full);
    if(smooth)interrupted(base,rows);
    Observations out{};
    for(size_t a=0;a<Skills;++a)std::copy(base[a].begin(),base[a].end(),out[a].begin());
    keys(out,frames);
    overlap(out[Deck],full);
    for(auto& row:out)row[Risk]=logCost(total);
    return out;
}
}
