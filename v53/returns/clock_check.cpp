// Check the prepared keyboard clock independently of fitted point values.
#include "model44.hpp"
#include <stdexcept>
#include <iostream>
using namespace chart_radar::v53;
using namespace chart_radar::v53::returns_o;
int main() {
    using Frames=std::vector<fingers::RowHit>;
    int checks=0;
    auto check=[&](bool ok){
        if(!ok)throw std::runtime_error("return-clock check "+std::to_string(checks));
        ++checks;
    };
    for(double speed:{.98,1.,1.02}) {
        // Uniform 9 ms rolls must remain a succession of single strokes.
        Frames roll;
        for(int i=0;i<120;++i)roll.push_back({i*.009/speed,1u<<(i%7)});
        check(prepared(roll).size()==roll.size());
        for(unsigned bit:{1u,2u,4u,8u,16u,32u,64u}) {
            const unsigned other=bit==64?1:bit<<1;
            Frames rows;
            for(int i=0;i<12;++i)rows.push_back({i*.12/speed,bit});
            rows.push_back({1.44/speed,bit});
            const auto first=rows.back().t;
            rows.push_back({1.449/speed,other});
            rows.push_back({1.458/speed,bit});
            const auto steps=prepared(rows);
            check(steps.size()==14);
            check(steps[12].keys==(bit|other) && steps[13].keys==bit);
            check(std::abs(steps[12].t-first)<.000001);
        }
        // Each cycle has three staggered fingers, then room for a new attack.
        Frames pulse;
        for(int i=0;i<96;++i)for(int j=0;j<3;++j)
            pulse.push_back({(.112*i+.0093*j)/speed,1u<<j});
        auto steps=prepared(pulse);
        for(int i=0;i<80;++i)check(steps.at(steps.size()-1-i).keys==7);
    }
    std::cout<<checks<<" return-clock checks passed\n";
}
