// Locate observable examples in the saved keyboard clock. Diagnostics only.
#include "model44.hpp"
#include "fingers.hpp"
#include <iomanip>
#include <iostream>
using namespace chart_radar::v53::fingers;
using Times = std::array<int64_t,4>;

struct Split {
    unsigned hand=0;
    Times times{};
    int64_t worst=0;
    void visit(const Times& t,unsigned side) {
        auto duration=std::max({t[3]-t[2],t[2]-t[1],t[1]-t[0]});
        if(!hand || duration<worst) { hand=side; times=t; worst=duration; }
    }
};

int main() {
    std::cout<<std::setprecision(15);
    size_t n;
    for(std::string md;std::cin>>md>>n;) {
        std::array<Groups,7> lanes{};
        std::array<std::vector<unsigned>,7> counts{};
        double peak=0.,total=0.,then=0.;
        int64_t at=-1;
        unsigned lane=0,p=0;
        std::string recent="-";
        Split split;
        Times left{},right{};
        unsigned pattern[2]={};
        for(size_t i=0;i<n;++i) {
            int64_t us;unsigned k;
            if(!(std::cin>>us>>k))return 1;
            const double now=us*1.e-6, dt=i?std::max(.001,now-then):0.;
            for(unsigned side=0;side<2;++side) {
                unsigned keys=side?(k>>4)&7:k&7;
                if(!keys)continue;
                auto& t=side?right:left;
                t={t[1],t[2],t[3],us};
                pattern[side]=((pattern[side]<<3)|keys)&07777;
                if(pattern[side]==05252 || pattern[side]==02525)
                    split.visit(t,pattern[side]==05252?1+side:3+side);
            }
            double sum=0.;
            for(unsigned j=0;j<7;++j)if(k&(1u<<j)) {
                auto& f=lanes[j];
                const double gap=std::max(.001,now-f.last);
                bool direct=p&(1u<<j);
                f.strike(now,direct || (gap<.16 && gap<1.4*f.step),std::max(.04,dt));
                auto& v=counts[j];
                if(f.length==1) {
                    if(!f.previous)v.clear();
                    else v.push_back(f.previous);
                }
                if((k&(k-1)) && k==p)continue;
                sum+=f.surprise;
                if(f.surprise>peak) {
                    peak=f.surprise;lane=j+1;at=us;recent.clear();
                    for(size_t z=v.size()>7?v.size()-7:0;z<v.size();++z)
                        recent+=(recent.empty()?"":"-")+std::to_string(v[z]);
                }
            }
            total+=sum*sum;
            p=k;then=now;
        }
        const char* patterns[]={"-","13/2/13/2","57/6/57/6","2/13/2/13","6/57/6/57"};
        std::cout<<md<<'\t'<<patterns[split.hand];
        for(auto t:split.times)std::cout<<'\t'<<(split.hand?t:-1);
        std::cout<<'\t'<<lane<<'\t'<<at<<'\t'<<recent<<'\t'<<peak<<'\t'<<std::sqrt(total)<<'\n';
    }
    return !std::cin.eof();
}
