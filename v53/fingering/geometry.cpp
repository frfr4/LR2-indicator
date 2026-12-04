#include "model44.hpp"
#include <load_r.hpp>
#include <iostream>
#include <iomanip>
using namespace chart_radar;
using namespace chart_radar::v53;
#include "keyboard_s.hpp"
using namespace chart_radar::v53::fingering;
template<class Rows>
void emit(const std::string& md,const Rows& keys,const Motion&,const Rows&,double) {
    auto pattern=keys;
    for(size_t i=0;i<pattern.size();++i)pattern[i].t=.1*i;
    const auto study=fingering::keyboard(pattern);
    std::cout<<md;
    for(auto& layout:study)for(auto v:layout)std::cout<<'\t'<<v;
    std::cout<<'\n';
}
int main(int argc,char** argv) try {
    std::cout<<std::setprecision(15);
    std::ios::sync_with_stdio(false);std::cin.tie(nullptr);
    struct Event { double t; unsigned keys, scratch; };
    for(std::string md;std::cin>>md;) {
        double total;
        if(!(std::cin>>total))return 1;
        Motion hand{};
        for(auto& channel:hand.signal)for(auto& v:channel)if(!(std::cin>>v))return 1;
        size_t n;
        if(!(std::cin>>n))return 1;
        std::vector<Event> rows(n);
        for(auto& row:rows) {
            int64_t us;
            if(!(std::cin>>us>>row.keys))return 1;
            row.t=us*1.e-6;
        }
        if(!(std::cin>>n))return 1;
        std::vector<Event> full(n);
        for(auto& row:full) {
            int64_t us;
            if(!(std::cin>>us>>row.keys>>row.scratch))return 1;
            row.t=us*1.e-6;
        }
        emit(md,rows,hand,full,total);
    }
    return std::cin.eof() && std::cout.good()?0:2;
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n';return 3; }
