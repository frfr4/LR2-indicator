// Compare the streaming fractional search with explicit enumeration.
// Includes misplaced starts and changing density, not only uniform clocks.
#include "model44.hpp"
#include <iostream>
#include <random>
#include <stdexcept>
using chart_radar::v53::cadence::Series;
int main() {
    std::mt19937 gen(531204);
    const auto check=[](bool ok){if(!ok)throw std::runtime_error("all-span demand check");};
    size_t trials=0;
    for(int n=0;n<112;++n)for(int scenario=0;scenario<14;++scenario) {
        Series s;
        double t=scenario*.0417;
        for(int j=0;j<n;++j) {
            t+=.00001*(gen()%35000)+(gen()%10==0?gen()%12:0);
            s.add(t,(gen()%80)*.1);
        }
        auto p=s.maximum();
        double best=0.;
        for(size_t i=0;i<s.attacks.size();++i) {
            double work=0.;
            for(size_t j=i;j<s.attacks.size();++j) {
                work+=s.attacks[j].second;
                best=std::max(best,work/(s.attacks[j].first-s.attacks[i].first+8./9.));
            }
        }
        check(std::abs(best-p.rate)<1.e-8);
        if(best>0.) {
            Series shifted;
            for(auto a:s.attacks)shifted.add(a.first+197.431,a.second);
            check(std::abs(shifted.maximum().rate-best)<1.e-8);
            s.add(t+61.,.01);
            check(s.maximum().rate+1.e-9>=best);
        }
        ++trials;
    }
    std::cout<<trials<<" exhaustive interval checks passed\n";
    for(int bpm:{75,90,105,115,120,123,128,132,140,150,165,180,195,210,240}) {
        Series s;
        double last=0.;
        for(int i=0;i<1500;++i) {
            s.add(i*15./bpm,1.);
            const auto p=s.maximum();
            check(p.rate>last);
            check(std::abs(p.end-p.start-i*15./bpm)<1.e-7);
            last=p.rate;
        }
    }
    std::cout<<"22500 successive phrase lengths passed\n";
}
