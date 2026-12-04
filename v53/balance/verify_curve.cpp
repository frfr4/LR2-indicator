#include "model44.hpp"
#include <iostream>
#include <iomanip>
#include <sstream>
using namespace chart_radar::v53::tempo_q;
int main() {
    std::cout<<std::setprecision(15);
    unsigned long long comparisons=0;
    for(std::string line;std::getline(std::cin,line);) {
        std::istringstream in(line);
        std::string id;double v;Pair x;
        if(!(in>>id>>v))return 1;
        std::vector<Pair> knots;
        while(in>>x[0]>>x[1])knots.push_back(x);
        auto eval=[&](double t){auto a=integrate(t,[&](int i){return knots.at(i);});for(int j=0;j<2;++j)a[j]=chart_radar::v53::balance::scaled(3+j,a[j],0.,0.);return a;};
        // Sweep a continuous range of rates, not just the three reported cells.
        auto last=eval(v-.70);
        for(int i=-699;i<=100;++i) {
            auto next=eval(v+i*.001);
            for(int j=0;j<2;++j) {
                if(!std::isfinite(next[j]) || next[j]<last[j] || (last[j]>0. && next[j]==last[j]))
                    {std::cerr<<id<<" failed at "<<i<<' '<<j<<'\n';return 2;}
                ++comparisons;
            }
            last=next;
        }
        std::cout<<id;
        for(double speed:{.98,1.,1.02})for(double value:eval(v+std::log(speed)))
            std::cout<<'\t'<<value;
        std::cout<<'\n';
    }
    std::cerr<<comparisons<<" comparisons\n";
    return std::cout.good() && comparisons?0:3;
}
