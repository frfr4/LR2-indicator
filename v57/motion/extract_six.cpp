// Extract frozen physical event prices from all approved original clocks.
#include "mechanics.hpp"
#include <iostream>
#include <iomanip>
namespace cr=chart_radar;namespace v=cr::v53;namespace m=cr::v57::motion;
int main()try {
    std::cout<<std::setprecision(17);std::ios::sync_with_stdio(false);std::cin.tie(nullptr);
    size_t count=0;
    for(std::string md;std::cin>>md;) {
        double total;v::Motion hand{};size_t n;
        if(!(std::cin>>total))return 2;for(auto& c:hand.signal)for(auto& x:c)if(!(std::cin>>x))return 2;
        if(!(std::cin>>n))return 2;std::vector<v::tempo_q::Sample> keys;
        for(size_t i=0;i<n;++i){int64_t us;unsigned k;if(!(std::cin>>us>>k))return 2;keys.push_back({us*1.e-6,k,false});}
        if(!(std::cin>>n))return 2;for(size_t i=0;i<n;++i){int64_t us;unsigned k,s;if(!(std::cin>>us>>k>>s))return 2;}
        std::array<m::Features,2> all{};
        for(unsigned d=0;d<2;++d)all[d]=m::measure(keys,"1234567",d).peak;
        std::cout<<"{\"id\":\""<<md<<"\",\"features6_by_device\":[";
        for(unsigned d=0;d<2;++d){if(d)std::cout<<',';std::cout<<'[';for(size_t j=0;j<6;++j){if(j)std::cout<<',';std::cout<<all[d][j];}std::cout<<']';}
        std::cout<<"],\"features6_mean\":[";for(size_t j=0;j<6;++j){if(j)std::cout<<',';std::cout<<.5*(all[0][j]+all[1][j]);}std::cout<<"]}\n";
        if(++count%200==0)std::cerr<<count<<'\n';
    }
    return std::cin.eof()&&std::cout.good()?0:2;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
