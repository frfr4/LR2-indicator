#include "model44.hpp"
#include <cmath>
#include <iostream>
#include <stdexcept>

using namespace chart_radar::v53::field;
Phrases at(std::initializer_list<unsigned> masks,double gap) {
    std::vector<Attack> v;
    for(auto key:masks)v.push_back({gap*v.size(),key});
    return phrases(v);
}

int main() {
    unsigned count=0;
    auto require=[&](bool ok) {
        if(!ok)throw std::runtime_error("phrase contrast "+std::to_string(count));
        ++count;
    };
    for(double g:{.055,.105,.160,.220}) {
        const auto fixed=at({3,3,3,3},g);
        require(fixed.flow==0. && fixed.stop==0. && fixed.stagger==0.);
        const auto same=at({16,1,3,32},g);
        const auto other=at({16,1,65,32},g);
        require(same.stop>other.stop && other.stop>0.);
        require(same.stop==at({4,64,96,2},g).stop);
        require(at({16,1,3,1},g).stop==0.);
        require(at({16,3,7,32},g).stop==0.);
        require(at({1,2,4},g).stagger>at({1,2,1},g).stagger);
        require(at({3,12,48,1},g).flow>at({3,12,24,1},g).flow);
        require(at({3,12,48,1},g).flow==at({3,12,48,1,1},g).flow);
        require(at({3,12,48,1},g).flow>at({3,12,16,1},g).flow);
        require(at({16,1,3,32},g).stop>at({16,1,3,32},g*1.1).stop);
        require(at({1,2,4},g).stagger>at({1,2,4},g*1.1).stagger);
    }
    std::vector<Attack> chain;
    double last=0.;
    for(int n:{1,4,37,211,1024}) {
        while(chain.size()<size_t(n*4))
            for(auto k:{16u,1u,3u,32u})chain.push_back({.09*chain.size(),k});
        const auto pressure=phrases(chain);
        require(pressure.stop>last);
        last=pressure.stop;
    }
    std::cout<<count<<" field contrasts passed\n";
}
