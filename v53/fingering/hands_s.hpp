#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <vector>
#include <bitset>

namespace chart_radar::v53::fingering {
// Each string lists original lanes from physical left to right. A mirror
// reverses the seven keys, leaving the turntable on the player's side.
inline constexpr const char* orders[]={"1234567","7654321","1357246","6427531","1324657","7564231"};
enum Channel { Rate, Return, Separate, Pivot, Turn, Chord, Skew, Wheel, Effort, Endurance, Channels };
enum Moment { Mean, Fourth, Eighth, Peak, Ending, Suffix, Moments };
using Vector=std::array<double,Channels>;
using Profile=std::array<Vector,Moments>;
using Study=std::array<Profile,12>;
inline unsigned count(unsigned m){return unsigned(std::bitset<8>(m).count());}
inline double sq(double v){return v*v;}
inline double fourth(double v){return sq(sq(v));}
inline double root(double v){return std::sqrt(std::sqrt(v));}
struct Map {
    unsigned hand[128][2]{};
    explicit Map(const char* order,bool controller,bool exchange=false) {
        // Digits 0..3 are thumb to ring, as in v53/fingers.hpp.
        constexpr unsigned kb[]={8,4,2,1,2,4,8},pad[]={1,4,2,2,1,4,8};
        for(unsigned mask=1;mask<128;++mask)for(unsigned i=0;i<7;++i) {
            unsigned slot=exchange?6-i:i;
            if(mask&(1u<<(order[slot]-'1')))hand[mask][i>=3]|=controller?pad[i]:kb[i];
        }
    }
};
struct Hand {
    unsigned before=0,prior=0;
    double last=-1.,period=0.,load=0.,sustain=0.;
    std::array<double,4> debt{};
    Vector act(double t,unsigned grip,bool deck,bool controller,double decay,double longDecay) {
        Vector a{};
        load*=decay;sustain*=longDecay;
        for(auto& x:debt)x*=decay;
        const double n=count(grip);
        const double wheel=deck?(controller?1.70:1.05):0.;
        if(grip) {
            const double dt=last<0.?0.:t-last;
            const double proximity=last<0.?0.:std::exp(-dt/.245);
            unsigned released=prior&~grip,added=grip&~prior,same=grip&prior;
            double stress=0.,total=0.;
            for(unsigned j=0;j<4;++j)if(grip&(1u<<j)) {
                stress=std::max(stress,debt[j]);total+=debt[j];debt[j]+=1.;
            }
            // Alternating adjacent fingers, releasing the middle finger
            // between others, or rearticulating a grip around a pivot.
            auto oppose=[&](unsigned i,unsigned j) {
                return double(((released&i)&&(added&j))||((released&j)&&(added&i)));
            };
            const double near=oppose(4,8)+.60*oppose(2,4)+.25*oppose(1,2);
            auto split=[&](unsigned outer,unsigned inner) {
                return double(((released&outer)==outer&&(added&inner))||
                              ((added&outer)==outer&&(released&inner)));
            };
            const double inside=split(10,4)+.6*split(5,2);
            const double swap=double(added&&released);
            const double spread=double((grip&8)&&(grip&1))+.55*double((grip&8)&&(grip&2));
            const double flip=swap*(before==grip&&prior!=grip);
            const double uneven=period>0.?std::abs(dt-period)/(dt+period):0.;
            a[Return]=(stress+.5*total/n)/.24;
            a[Separate]=proximity*(near+inside)*(1.+.5*flip)/.24;
            a[Pivot]=proximity*swap*std::sqrt(double(count(same)*count(released|added)))/.24;
            a[Turn]=proximity*(.5*flip+(swap+count(same))*uneven)/.24;
            a[Chord]=(.5*n*(n-1.)+.35*spread)/.24;
            before=prior;prior=grip;period=dt;last=t;
        }
        const double mass=n+wheel;
        a[Rate]=(load+.5*mass)/.24;
        a[Endurance]=(sustain+.5*mass)/2.8;
        // Wheel-induced loss of finger independence persists beyond the row.
        if(deck)a[Wheel]=wheel*(n+load)/.24;
        load+=mass;sustain+=mass;
        return a;
    }
};
struct Hit {double count;Vector work;};
template<class Rows> Profile play(const Rows& full,double normal,const Map& map,bool controller) {
    Profile out{};
    Hand h[2]{};double prior=0.,wheel=0.,heads=0.;
    std::vector<Hit> hits;hits.reserve(full.size());
    for(const auto& row:full) {
        unsigned mask=unsigned(row.keys)&127u;
        const double n=count(mask)+int(bool(row.scratch));
        if(n==0.)continue;
        const double t=row.t,dt=t-prior;
        const double decay=std::exp(-dt/.24),slow=std::exp(-dt/2.8);
        const auto a=h[0].act(t,map.hand[mask][0],row.scratch,controller,decay,slow);
        const auto b=h[1].act(t,map.hand[mask][1],false,controller,decay,slow);
        Vector x{};
        for(unsigned j=0;j<Channels;++j)x[j]=std::hypot(a[j],b[j]);
        x[Skew]=std::abs(a[Rate]-b[Rate]);
        wheel*=decay;
        x[Wheel]+=wheel*count(map.hand[mask][0])/.24;
        if(row.scratch)wheel+=controller?1.70:1.05;
        // Compare the two occupied hands before merging them. Simultaneous
        // independent motions require coordination but do not share a finger.
        auto cost=[](const Vector& v) {
            return v[Rate]+.34*v[Endurance]+1.20*v[Return]+.65*v[Separate]+
                   .68*v[Pivot]+.52*v[Turn]+.42*v[Chord];
        };
        x[Effort]=std::hypot(cost(a),cost(b))+.17*x[Skew]+.35*x[Wheel];
        hits.push_back({n,x});heads+=n;prior=t;
    }
    if(heads==0. || !(normal>0.))return out;
    // Recovery is counted in gauge points, independently of elapsed time.
    const double gain=1.2*normal/heads;
    double after=0.;
    for(auto it=hits.rbegin();it!=hits.rend();++it) {
        const double n=it->count;
        const double weight=std::exp(-after/20.)*(-std::expm1(-gain*n/20.));
        after+=gain*n;
        for(unsigned j=0;j<Channels;++j) {
            const double v=it->work[j],p=fourth(v);
            out[Mean][j]+=n*v;out[Fourth][j]+=n*p;out[Eighth][j]+=n*p*p;
            out[Peak][j]=std::max(out[Peak][j],v);
            out[Ending][j]+=weight*p;
            out[Suffix][j]=std::max(out[Suffix][j],gain*out[Fourth][j]/(20.+after));
        }
    }
    for(unsigned j=0;j<Channels;++j) {
        out[Mean][j]/=heads;out[Fourth][j]=root(out[Fourth][j]/heads);
        out[Eighth][j]=std::sqrt(root(out[Eighth][j]/heads));
        out[Ending][j]=root(out[Ending][j]);out[Suffix][j]=root(out[Suffix][j]);
    }
    return out;
}
template<class Rows> Study measure(const Rows& full,double normal) {
    Study out{};
    for(int i=0;i<12;++i)out[i]=play(full,normal,Map(orders[i/2],bool(i%2)),bool(i%2));
    return out;
}
}
