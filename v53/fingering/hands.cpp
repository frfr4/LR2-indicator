#include "model44.hpp"
#include <load_r.hpp>
#include <iostream>
#include <iomanip>
using namespace chart_radar;
using namespace chart_radar::v53;
#include "hands_s.hpp"
using namespace chart_radar::v53::fingering;
#ifdef RESERVE
// Diagnostic panel disjoint from the six training layouts. Keep mirrors paired.
#include <random>
static auto panel() {
    std::vector<std::string> pool;
    std::string q="1234567";
    do {
        if(q.front()>q.back()||std::find(std::begin(orders),std::end(orders),q)!=std::end(orders))continue;
        pool.push_back(q);
    } while(std::next_permutation(q.begin(),q.end()));
    std::mt19937 gen(53019);
    std::vector<std::string> chosen;
    for(int i=0;i<24;++i) {
        auto& x=pool[gen()%pool.size()];
        chosen.push_back(x);chosen.emplace_back(x.rbegin(),x.rend());
        x=pool.back();pool.pop_back();
    }
    return chosen;
}
#endif
template<class Rows>
void emit(const std::string& md,const Rows&,const Motion&,const Rows& full,double) {
    int heads=0;
    for(const auto& r:full)heads+=balance::width(r.keys)+int(r.scratch);
#ifdef RESERVE
    static const auto sample=panel();
    std::cout<<md;
    for(auto& order:sample)for(int j=0;j<2;++j)
        std::cout<<'\t'<<play(full,defaultGaugeTotal(heads),Map(order.c_str(),j),j)[Fourth][Effort];
#else
    const auto study=measure(full,defaultGaugeTotal(heads));
    std::cout<<md;
    for(auto& layout:study)for(auto& moment:layout)for(auto v:moment)std::cout<<'\t'<<v;
#endif
    std::cout<<'\n';
}
int main(int argc,char** argv) try {
    std::cout<<std::setprecision(15);
    std::ios::sync_with_stdio(false);std::cin.tie(nullptr);
#ifdef RESERVE
    for(auto& s:panel())std::cerr<<s<<'\n';
#endif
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
