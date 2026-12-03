// Inspect v53M with the actual game decoder. No title/grade input.
#include "model44.hpp"
#include <iomanip>
#include <iostream>
using namespace chart_radar;
using namespace chart_radar::v53;
int main(int argc, char** argv) try {
    std::cout<<std::setprecision(16);
    for(int i=1;i<argc;++i) {
        const std::filesystem::path path(argv[i]);
        auto md=path.stem().string();
        RadarTempo tempo;
        auto chart=decodeChart(path,7,unsigned(std::stoul(md.substr(0,8),nullptr,16)),&tempo);
        const auto s=v44::measure(chart,tempo);
        const auto scores=v44::scores(s);
        auto phys=v47::physicalAxes(s.human,s,s.scratch,s.stagger);
        const auto& z=s.scrollReading;
        const auto& x=s.actions;
        std::cout<<md;
        for(auto a:detailOrder)std::cout<<'\t'<<scores[a];
        for(double v:{s.duration,s.heads,s.total,s.normalTotal,s.avgDensity,s.pattern.stamina,
                      phys[Stamina],s.dose[Stamina],s.sustained[Stamina],
                      phys[Soflan],z.dose(),z.peak,z.sustained,z.upper,z.mean,z.equivalentSeconds,z.exposure,
                      v46::visualEnergy(z.context)})
            std::cout<<'\t'<<v;
        for(double v:z.context)std::cout<<'\t'<<v;
        for(const auto& axis:x)for(double v:axis)std::cout<<'\t'<<v;
        std::cout<<'\n';
    }
    return std::cout.good()?0:2;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
