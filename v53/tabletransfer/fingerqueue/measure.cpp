#include "../../identifiability/events/events.hpp"
#include "hands_s.hpp"
#include <iomanip>
#include <iostream>

namespace es = chart_radar::event_sidecar;
namespace f = chart_radar::v53::fingering;
constexpr std::array<double,4> periods{.060,.085,.110,.145};
using Moments = std::array<double,3>;

Moments waits(const std::vector<es::Edge>& events, const f::Map& map,
              bool controller, double period, bool together, unsigned total) {
    double ready[2][5]{};
    double sum=0., peak=0., ending=0.;
    unsigned heads=0;
    for (const auto& e:events) {
        heads += f::count(e.heads);
        const double position=double(heads)/total;
        for (unsigned side=0; side<2; ++side) {
            const unsigned turntable = side==0 ? 16 : 0;
            const unsigned down=map.hand[e.heads&127][side] | ((e.heads&128) ? turntable : 0);
            const unsigned releases=map.hand[e.releases&127][side] | ((e.releases&128) ? turntable : 0);
            double start=e.t;
            for (unsigned finger=0; finger<5; ++finger) {
                const unsigned key=1u<<finger;
                const double service=period*(finger==4 ? (controller ? 1.70 : 1.05) : 1.);
                if (releases&key) ready[side][finger]=std::max(e.t,ready[side][finger])+service;
                if (together && (down&key)) start=std::max(start,ready[side][finger]);
            }
            for (unsigned finger=0; finger<5; ++finger) if (down&(1u<<finger)) {
                const double begin=std::max(start,ready[side][finger]);
                const double delay=begin-e.t;
                sum+=delay;
                peak=std::max(peak,delay);
                ending+=position*position*delay;
                ready[side][finger]=begin+period*(finger==4 ? (controller ? 1.70 : 1.05) : 1.);
            }
        }
    }
    return {sum/total,peak,ending/total};
}

int main() try {
    std::cout<<"md5"<<std::setprecision(17);
    for (const auto* arm:{"together","independent"}) for (double period:periods)
        for (const auto* device:{"keys","pad"}) for (auto stat:{"mean","peak","ending"})
            for (auto agg:{"avg","range"})
                std::cout<<'\t'<<arm<<'_'<<std::lround(1000*period)<<'_'<<device<<'_'<<stat<<'_'<<agg;
    std::cout<<'\n';
    for (std::string file; std::getline(std::cin,file);) {
        const std::filesystem::path path(file);
        const auto md=path.stem().string();
        const auto chart=es::read(path,es::catalogSeed(md));
        unsigned total=0;
        for (const auto& e:chart.edges) total+=f::count(e.heads);
        if (!total) throw std::runtime_error("empty SP7");
        std::cout<<md;
        for (bool together:{true,false}) for (double period:periods) for(bool pad:{false,true}) {
            Moments sums{},lo{},hi{};
            unsigned n=0;
            for(auto order:f::orders) {
                const auto values=waits(chart.edges,f::Map(order,pad),pad,period,together,total);
                if(n++==0) lo=hi=values;
                for(size_t k=0;k<values.size();++k) {
                    sums[k]+=values[k];lo[k]=std::min(lo[k],values[k]);hi[k]=std::max(hi[k],values[k]);
                }
            }
            for(size_t k=0;k<sums.size();++k) std::cout<<'\t'<<sums[k]/n<<'\t'<<hi[k]-lo[k];
        }
        std::cout<<'\n';
    }
    return !(std::cin.eof() && std::cout.good());
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
