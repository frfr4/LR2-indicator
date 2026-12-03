#pragma once
#include "together.hpp"
namespace chart_radar::v53::transfer {
using namespace independent;

// A filler can lie between strikes on one key. The perceived end of
// the group depends on the player. Keep direct strikes intact, integrating
// the continuation of interrupted groups over a range of return speeds.
inline void interrupted(together::Observations& out,const std::vector<fingers::RowHit>& rows) {
    constexpr int half=12;
    fingers::Groups lane[7][2*half+1]{};
    Effort work;
    double surprise=0.;
    std::vector<v50::Hit> actions;
    for(const auto& r:rows)
        actions.push_back({r.t,0.,actions.empty()?1.:r.t-actions.back().t,r.keys,0});
    const auto known=v50::repeatedMotifs(actions);
    for(size_t i=0;i<rows.size();++i) {
        const unsigned k=rows[i].keys,prev=i?rows[i-1].keys:0;
        const int width=countKeys(k);
        const double dt=i?std::max(.001,rows[i].t-rows[i-1].t):0.;
        double change=0.,skipped=0.;
        for(int j=0;j<7;++j)if(k&(1u<<j)) {
            for(int b=-half;b<=half;++b) {
                auto& f=lane[j][b+half];
                const double gap=std::max(.001,rows[i].t-f.last);
                const bool direct=bool(prev&(1u<<j));
                const double limit=.160+.003*b;
                f.strike(rows[i].t,direct || (gap<limit && gap<1.4*f.step),std::max(.04,dt));
                if(width>1 && k==prev)continue;
                const double w=double(half+1-std::abs(b))/((half+1)*(half+1));
                change+=w*f.surprise;
                skipped+=w*f.skip;
            }
        }
        if(!known[i] || (k==prev && width==1))surprise+=change*change;
        Bank bank{};
        bank[Coordination][5]=change;
        bank[Coordination][6]=skipped;
        work.add(dt,bank,width);
    }
    for(size_t k=0;k<10;++k) {
        out[Coordination][105+k]=work.peak[Coordination][25+k];
        out[Rehit][85+k]=work.peak[Coordination][25+k];
    }
    out[Coordination][163]=std::sqrt(surprise);
}
}
