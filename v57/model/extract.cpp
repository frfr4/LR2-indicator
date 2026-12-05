// Read-only native v54 physical basis extraction. No candidate fit is made.
#include "basis.hpp"
#include <iostream>
#include <iomanip>

namespace cr=chart_radar;
namespace v=cr::v53;
namespace jf=cr::v57::jack_family;

int main()try {
    std::cout<<std::setprecision(17);
    size_t count=0;
    for(std::string md;std::cin>>md;) {
        double total;v::Motion hand{};size_t size;
        if(!(std::cin>>total))return 2;
        for(auto& channel:hand.signal)for(auto& value:channel)if(!(std::cin>>value))return 2;
        if(!(std::cin>>size))return 2;
        std::vector<v::tempo_q::Sample> keys,full;
        for(size_t i=0;i<size;++i) {int64_t us;unsigned k;if(!(std::cin>>us>>k))return 2;keys.push_back({us*1.e-6,k,false});}
        if(!(std::cin>>size))return 2;
        for(size_t i=0;i<size;++i) {int64_t us;unsigned k,s;if(!(std::cin>>us>>k>>s))return 2;full.push_back({us*1.e-6,k,bool(s)});}
        const auto actions=v::returns_o::observe(keys,hand,full,total);
        // The normal TOTAL affects only Load.trace. Peak/work used by all
        // six keyboard/scratch axes are exactly independent of this argument.
        const auto load=v::balance::measure(keys,full,1.);
        const auto features=jf::basis(actions,load);
        const auto predicted=jf::predict(features);
        const auto notes=cr::v54::notes::measure(keys,actions[0],load.peak[0],load.work[0]);
        std::array<double,6> raw{},display{};
        for(size_t a=0;a<6;++a) {
            const size_t j=a==5?6:a;
            const double value=a==0?v::returns_o::points(0,notes.reading):
                (a==3||a==4?actions[a][v::field::Gesture+2]:v::returns_o::points(a,actions[a]));
            const double peak=a==0?notes.peak:load.peak[j],work=a==0?notes.work:load.work[j];
            raw[a]=v::balance::scaled(j,value,peak,work);
            display[a]=std::round(100.*raw[a])/100.;
        }
        std::cout<<"{\"id\":\""<<md<<"\",\"features\":[";
        for(size_t i=0;i<features.size();++i){if(i)std::cout<<',';std::cout<<features[i];}
        std::cout<<"],\"native_raw_six\":[";
        for(size_t i=0;i<raw.size();++i){if(i)std::cout<<',';std::cout<<raw[i];}
        std::cout<<"],\"native_display_six\":[";
        for(size_t i=0;i<display.size();++i){if(i)std::cout<<',';std::cout<<display[i];}
        std::cout<<"],\"basis_target_raw\":["<<predicted[0]<<','<<predicted[1]<<','<<predicted[2]<<"]}\n";
        if(++count%100==0)std::cerr<<"{\"clock_charts_completed\":"<<count<<"}\n";
    }
    return std::cin.eof()&&std::cout.good()?0:2;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
