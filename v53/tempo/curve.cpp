#include "model44.hpp"
#include <iostream>
#include <iomanip>
using namespace chart_radar;
using namespace chart_radar::v53;
template<class Rows>
void emit(const std::string& md,const Rows& keys,const Motion& hand,const Rows& full,double total) {
#ifdef DEBT_TEST
    int n=0;for(auto& r:full)n+=countKeys(r.keys)+int(r.scratch);
    std::cout<<md<<'\t'<<n;
    auto act=returns_o::observeAt(keys,hand,full,total);
    for(size_t i=0;i<act.size();++i) {
        act[i][field::Risk]=0.;
        std::cout<<'\t'<<returns_o::effortAt(i,act[i],true);
    }
    for(auto v:debt::measure(full,total,n))std::cout<<'\t'<<v;
    std::cout<<'\n';
#elif defined(LIVE_TEST)
    std::cout<<md;
    for(double speed:{.98,1.,1.02}) {
#ifdef REDECODE
        if(speed==1.)continue; // Unchanged integer microseconds already checked by LIVE_TEST.
#endif
        auto moved=keys;
        for(auto& row:moved)row.t/=speed;
#ifdef REDECODE
        const auto pair=tempo_q::measure(tempo_q::source(moved),total);
#else
        const auto pair=tempo_q::measure(moved,total);
#endif
        for(double x:pair)std::cout<<"\t"<<x;
    }
    std::cout<<"\n";
#elif defined(CHECK_CLOCK)
    tempo_q::Clock clock(keys);
    double worst=0.;
    for(double speed:{.5,.75,.98,1.02,1.25,1.5,2.}) {
        auto moved=keys;
        for(auto& r:moved)r.t/=speed;
        tempo_q::Clock other(moved);
        if(clock.shape.size()!=other.shape.size() || clock.independentReturn!=other.independentReturn)
            throw std::runtime_error("changed structure: "+md);
        if(clock.shape.size()>1 && std::abs(other.logRate-clock.logRate-std::log(speed))>1.e-9)
            throw std::runtime_error("changed rate: "+md);
        for(size_t i=0;i<clock.shape.size();++i)
            worst=std::max(worst,std::abs(clock.shape[i].t-other.shape[i].t));
    }
    if(worst>1.01e-9)throw std::runtime_error("changed shape: "+md);
    std::cout<<md<<'\t'<<worst<<'\n';
#else
    tempo_q::Clock clock(keys);
    std::cout<<md<<'\t'<<clock.logRate;
    for(int i=0;i<=std::max(0.,std::ceil((clock.logRate-tempo_q::origin)/tempo_q::step))+2;++i) {
        auto pair=clock.sample(tempo_q::origin+tempo_q::step*i,total);
        std::cout<<'\t'<<pair[0]<<'\t'<<pair[1];
    }
    std::cout<<'\n';
#endif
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
