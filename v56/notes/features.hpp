#pragma once
#include "../../v55/notes/features.hpp"

// Native v54 measurement terms plus separately observed event costs.
// No displayed NOTES score, competing-axis score or chart identity is read.
namespace chart_radar::v56::notes {
using Row=v55::notes::Row;
struct Full {double t;unsigned keys;bool scratch;};
inline constexpr size_t Dimensions=64;
using Features=std::array<double,Dimensions>;
inline std::array<double,4> basis(const v54::notes::Display& d) {
    const double value=v53::returns_o::points(0,d.reading);
    return {value,value*std::log1p(value/v53::balance::centre),
        std::sqrt(value*v53::balance::units[0][0]*std::pow(d.peak,1.4)),
        std::sqrt(value*v53::balance::units[0][1]*std::pow(d.work,.65))};
}
inline unsigned remap(unsigned mask,const char* order) {
    unsigned out=0;
    for(unsigned j=0;j<7;++j)if(mask&(1u<<(order[j]-'1')))out|=1u<<j;
    return out;
}
inline v54::notes::Display display(const std::vector<Row>& rows,const char* order) {
    auto keys=rows;for(auto& r:keys)r.keys=remap(r.keys,order);
    std::vector<Full> full;for(const auto& r:keys)full.push_back({r.t,r.keys,false});
    const auto original=v53::returns_o::observeAt(keys,v53::Motion{},full,400.);
    return v54::notes::measure(keys,original[0],0.,0.);
}
inline Features measure(const std::vector<Row>& rows,const char* order,bool controller,
                        const v54::notes::Display& native) {
    Features out{};
    const auto b=basis(native);std::copy(b.begin(),b.end(),out.begin());
    const auto local=v55::notes::measure(rows,order,controller);
    for(size_t c=0;c<12;++c)for(size_t s=0;s<3;++s)out[4+c*3+s]=local[c*5+s];
    const v53::fingering::Map map(order,controller);
    std::array<double,2> fast{},slow{};
    std::array<std::array<double,4>,2> fingers{};
    std::array<double,8> peakFast{},peakMedium{},squares{};
    unsigned previous=0;double last=-100.;
    for(const auto& row:rows) {
        const unsigned k=row.keys&127u;if(!k)continue;
        const double now=std::nearbyint(row.t*1.e6)*1.e-6;
        const double gap=std::max(.001,now-last);
        for(unsigned h=0;h<2;++h) {
            fast[h]*=std::exp(-gap/.30);slow[h]*=std::exp(-gap/4.);
            for(double& f:fingers[h])f*=std::exp(-gap/.30);
        }
        const unsigned w=v55::notes::count(k),pw=v55::notes::count(previous);
        const unsigned fresh=v55::notes::count(k&~previous);
        const bool jump=previous&&w>=2&&fresh;
        const bool follower=previous&&!(k&previous)&&w==1&&pw>=2;
        const double active=jump?1.:follower?v53::independent::recover(gap,.265):0.;
        std::array<double,8> impulse{};
        // Read prior pressure before adding this event. Every keyboard event
        // updates pressure, including excluded singles and JACK prefix rows.
        if(active>0.) {
            impulse[0]=jump?fresh*std::sqrt(fast[0]+fast[1]):0.;
            impulse[1]=jump?fresh*std::sqrt(slow[0]+slow[1]):0.;
            for(unsigned h=0;h<2;++h) {
                const unsigned grip=map.hand[k][h],old=map.hand[previous][h];
                const unsigned added=grip&~old,removed=old&~grip,shared=grip&old;
                const double pressure=std::sqrt(fast[h]);
                const double enters=v55::notes::count(added),leaves=v55::notes::count(removed);
                impulse[2]+=follower?active*v55::notes::count(grip)*pressure:0.;
                impulse[3]+=active*enters*pressure;
                for(unsigned f=0;f<4;++f)if(grip&(1u<<f))
                    impulse[4]+=active*std::sqrt(fingers[h][f]);
                impulse[5]+=active*std::sqrt(enters*leaves)*pressure;
                impulse[6]+=active*std::sqrt(double(v55::notes::count(shared)*v55::notes::count(added|removed)))*pressure;
                impulse[7]+=active*v55::notes::count(grip)*std::sqrt(fast[1-h]);
            }
        }
        for(unsigned h=0;h<2;++h) {
            const unsigned grip=map.hand[k][h];
            fast[h]+=v55::notes::count(grip);slow[h]+=v55::notes::count(grip);
            for(unsigned f=0;f<4;++f)if(grip&(1u<<f))fingers[h][f]+=1.;
        }
        for(size_t c=0;c<8;++c) {
            const double v=impulse[c];
            peakFast[c]=peakFast[c]*std::exp(-gap/.25)+v;
            peakMedium[c]=peakMedium[c]*std::exp(-gap)+v;
            squares[c]+=v*v;
            out[40+c*3]=std::max(out[40+c*3],peakFast[c]/.25);
            out[40+c*3+1]=std::max(out[40+c*3+1],peakMedium[c]);
        }
        previous=k;last=now;
    }
    for(size_t c=0;c<8;++c)out[40+c*3+2]=std::sqrt(squares[c]);
    return out;
}
}
