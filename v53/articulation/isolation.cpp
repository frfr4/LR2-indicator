#include "model44.hpp"
#include <iostream>
#include <stdexcept>
#include <random>
using namespace chart_radar::v53::articulation;

// Change one observed pressure at a time. No other output may move, even
// when the perturbation changes the ordering of the six scores.
int main() {
    std::mt19937 gen(20261203);
    std::uniform_real_distribution<double> random(0.,2.);
    Observations x{};
    if(score(x)!=Results{})return 1;
    size_t n=0;
    for(int trial=0;trial<64;++trial) {
        for(size_t a=0;a<Skills;++a)for(size_t j=0;j<x[a].size();++j)
            x[a][j]=(j<200?chart_radar::v53::fingers::unit[a][j]:(j==Risk?.2:(j==Unit?.8:10.)))*random(gen);
        const auto base=score(x);
        for(size_t a=0;a<Skills;++a)for(size_t j=0;j<x[a].size();++j) {
            auto changed=x;
            changed[a][j]+=(j<200?chart_radar::v53::fingers::unit[a][j]:(j==Risk?.2:(j==Unit?.8:10.)))*random(gen)*5.;
            const auto after=score(changed);
            for(size_t b=0;b<Skills;++b)
                if(!std::isfinite(after[b]) || after[b]<base[b] || (a!=b && after[b]!=base[b]))
                    throw std::runtime_error("non-monotone or coupled response");
            ++n;
        }
    }
    std::cout<<n<<" isolated perturbations passed\n";
}
