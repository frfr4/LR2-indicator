#pragma once
#include "hands_s.hpp"

namespace chart_radar::v53::fingering {
// A transferable keyboard price uses no deck state and no threshold on
// the interval between keys. Positive decay, total work and maximum load
// all preserve the order of a speed-up of a fixed sequence.
using Work=std::array<double,12>;
using Keyboard=std::array<Work,12>;
template<class Rows> Keyboard keyboard(const Rows& keys) {
    Keyboard result{};
    constexpr unsigned take[]={Rate,Return,Separate,Pivot,Chord,Endurance};
    for(unsigned p=0;p<12;++p) {
        Map map(orders[p/2],bool(p%2));Hand hands[2]{};
        double prior=0.;
        for(auto& row:keys) {
            const unsigned mask=unsigned(row.keys)&127u;
            if(!mask)continue;
            const double dt=row.t-prior;prior=row.t;
            const double decay=std::exp(-dt/.24),slow=std::exp(-dt/2.8);
            const auto a=hands[0].act(row.t,map.hand[mask][0],false,false,decay,slow);
            const auto b=hands[1].act(row.t,map.hand[mask][1],false,false,decay,slow);
            for(size_t j=0;j<6;++j) {
                const unsigned i=take[j];
                const double z=std::hypot(a[i],b[i]);
                result[p][j]=std::max(result[p][j],z);
                result[p][6+j]+=count(mask)*fourth(z);
            }
        }
        for(size_t j=6;j<12;++j)result[p][j]=root(result[p][j]);
    }
    return result;
}
}
