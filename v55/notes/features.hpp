#pragma once
#include <array>
#include <algorithm>
#include <cmath>
#include <vector>

// Physical movement observations only. No chart identity, role annotation,
// other-axis score, density-only classifier or fitted coefficient is used here.
namespace chart_radar::v55::notes {
inline constexpr size_t Channels=12,Statistics=5;
inline constexpr const char* channelNames[]={"fresh_two","fresh_wide","single_follower",
    "repeated_js","repeated_hs","changing_grip","width_change","sustained_change",
    "hand_chord_fresh","hand_exchange","finger_neighbor","retained_pivot"};
inline constexpr const char* statisticNames[]={"peak_025","peak_1","root_work","peak_4","root_sustained_work"};
using Features=std::array<double,Channels*Statistics>;
struct Row {double t=0.;unsigned keys=0;};
inline unsigned count(unsigned mask) {return unsigned(__builtin_popcount(mask));}

inline Features measure(const std::vector<Row>& rows,const char* order,bool controller) {
    const v53::fingering::Map map(order,controller);
    Features out{};
    std::array<double,Channels> fast{},medium{},slow{},squares{},sustained{};
    unsigned previous=0,older=0;
    double last=-100.,priorGap=0.,changing=0.;
    for(const auto& row:rows) {
        const unsigned k=row.keys&127u;
        if(!k)continue;
        const double now=std::nearbyint(row.t*1.e6)*1.e-6;
        const double gap=std::max(.001,now-last);
        const unsigned w=count(k),pw=count(previous),ow=count(older);
        const unsigned fresh=count(k&~previous),released=count(previous&~k);
        const bool jump=previous && w>=2 && fresh;
        const bool follower=previous && !(k&previous) && w==1 && pw>=2;
        const double carry=v53::independent::recover(gap,.265);
        const double active=jump?1.:follower?carry:0.;
        std::array<double,Channels> impulse{};
        if(active>0.) {
            impulse[0]=w==2?fresh:0.;
            impulse[1]=w>=3?fresh:0.;
            impulse[2]=follower?carry:0.;
            const bool js=(w==2&&pw==1&&ow==2)||(w==1&&pw==2&&ow==1);
            const bool hs=(w>=3&&pw==1&&ow>=3)||(w==1&&pw>=3&&ow==1);
            const double linked=v53::independent::recover(std::max(.001,priorGap),.265);
            impulse[3]=js?active*std::max(1u,fresh)*linked:0.;
            impulse[4]=hs?active*std::max(1u,fresh)*linked:0.;
            impulse[5]=w>=2&&pw>=2?std::sqrt(double(fresh*released))*carry:0.;
            impulse[6]=active*std::abs(double(w)-double(pw));
            impulse[7]=jump?fresh*std::log1p(changing*std::exp(-gap/2.8)):0.;
            for(unsigned hand=0;hand<2;++hand) {
                const unsigned grip=map.hand[k][hand],old=map.hand[previous][hand];
                const unsigned added=grip&~old,removed=old&~grip,shared=grip&old;
                impulse[8]+=count(grip)>=2?active*count(added):0.;
                impulse[9]+=active*carry*std::sqrt(double(count(added)*count(removed)));
                auto oppose=[&](unsigned a,unsigned b) {
                    return double(bool(removed&a)&&bool(added&b))+
                           double(bool(removed&b)&&bool(added&a));
                };
                impulse[10]+=active*carry*(oppose(4,8)+.60*oppose(2,4)+.25*oppose(1,2));
                impulse[11]+=active*carry*std::sqrt(double(count(shared)*count(added|removed)));
            }
        }
        changing=changing*std::exp(-gap/2.8)+(jump?1.:0.);
        for(size_t c=0;c<Channels;++c) {
            const double value=impulse[c];
            fast[c]=fast[c]*std::exp(-gap/.25)+value;
            medium[c]=medium[c]*std::exp(-gap)+value;
            slow[c]=slow[c]*std::exp(-gap/4.)+value;
            squares[c]+=value*value;
            sustained[c]+=value*(slow[c]-.5*value);
            out[c*Statistics]=std::max(out[c*Statistics],fast[c]/.25);
            out[c*Statistics+1]=std::max(out[c*Statistics+1],medium[c]);
            out[c*Statistics+3]=std::max(out[c*Statistics+3],slow[c]/4.);
        }
        older=previous;previous=k;priorGap=gap;last=now;
    }
    for(size_t c=0;c<Channels;++c) {
        out[c*Statistics+2]=std::sqrt(squares[c]);
        out[c*Statistics+4]=std::sqrt(sustained[c]);
    }
    return out;
}
}
