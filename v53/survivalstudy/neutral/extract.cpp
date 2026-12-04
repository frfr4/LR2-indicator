#include "../survival.hpp"

// The HARD correction uses a matched POOR cost of 10 for all charts.
// The S path remains the sole owner of actual gauge damage.
int main(int argc,char** argv) try {
    using namespace survival_study;
    const double rate=argc==2?std::stod(argv[1]):1.;
    if(!(rate>0.) || argc>2)return 1;
    controls();
    std::ios::sync_with_stdio(false);std::cin.tie(nullptr);
    std::cout<<std::setprecision(17);
    for(std::string md;std::cin>>md;) {
        double ignored;
        if(!(std::cin>>ignored))return 1;
        for(int j=0;j<72;++j)if(!(std::cin>>ignored))return 1;
        std::size_t count;
        if(!(std::cin>>count))return 1;
        for(std::size_t j=0;j<count;++j)if(!(std::cin>>ignored>>ignored))return 1;
        if(!(std::cin>>count))return 1;
        std::vector<ending_study::Row> rows(count);
        int heads=0;std::int64_t previous=-1;
        for(auto& r:rows) {
            std::int64_t us;
            if(!(std::cin>>us>>r.keys>>r.wheel)||us<previous||r.keys>127||r.wheel>1||!(r.keys||r.wheel))return 1;
            r.time=us*1.e-6/rate;previous=us;
            heads+=hands::count(r.keys)+int(r.wheel);
        }
        std::cout<<md;
        for(int j=0;j<12;++j) {
            auto loads=ending_study::measure(rows,hands::Map(hands::orders[j/2],bool(j%2)),bool(j%2));
            for(double value:measure(loads,heads,10.))std::cout<<'\t'<<value;
        }
        std::cout<<'\n';
    }
    return std::cin.eof()&&std::cout.good()?0:1;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
