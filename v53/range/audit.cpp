// Run on an unmodified L.2 tree. Raw and pressure are intermediate signals,
// not calibrated ratings. Invert only the J log, after rounding, for diagnosis.
#include "model44.hpp"
#include <iostream>
#include <iomanip>
using namespace chart_radar;
using namespace chart_radar::v53;

template<class T> T prefix(const field::Reading& x) {
    T out{};
    std::copy_n(x.begin(),out.size(),out.begin());
    return out;
}

int main(int argc,char** argv) try {
    const char* names[]={"NOTES","TECH","DELAY","JACK","CHORD","SCRATCH"};
    std::cout<<std::fixed<<std::setprecision(2)
             <<"md5\taxis\tH_raw\tH\tpressure_raw\tI\tJ_pre_log_approx\tJ\tK\tL\tL2\n";
    for(int i=1;i<argc;++i) {
        const std::filesystem::path path(argv[i]);
        const auto md=path.stem().string();
        RadarTempo tempo;
        const auto chart=decodeChart(path,7,unsigned(std::stoul(md.substr(0,8),nullptr,16)),&tempo);
        double main=0.;
        const auto all=v37::timeline(chart,tempo,main);
        const auto obs=field::observe(independent::keyboard(chart,tempo),
                                      measureMotion(all,chart.notes),all,chart.total);
        for(size_t a=0;a<obs.size();++a) {
            const auto& x=obs[a];
            const auto h=prefix<fingers::Reading>(x);
            double raw=.62*fingers::motor(a,h);
            for(size_t t=0;t<160;++t) {
                const double u=h[t]/fingers::unit[a][t];
                raw+=fingers::weight[a][t]*2.*u/(1.+u)
                    +fingers::weight[a][t+fingers::CountFeatures]*2.*u*u/(1.+u*u);
            }
            double ref=0.;
            for(int l=0;l<24;++l)
                ref+=together::scale[l]*std::pow(std::log1p(x[together::Pressure+l]),2.5);
            const double j=transfer::points(a,prefix<transfer::Reading>(x));
            double v=j/std::exp(transfer::headerSlope*x[field::Risk]);
            if(v>750.)v=750.+145.*std::expm1((v-750.)/145.);
            const double l=field::points(a,x);
            std::cout<<md<<'\t'<<names[a]<<'\t'<<raw*500.<<'\t'<<fingers::points(a,h)
                     <<'\t'<<ref<<'\t'<<together::points(a,prefix<together::Reading>(x))
                     <<'\t'<<v<<'\t'<<j<<'\t'<<articulation::points(a,prefix<articulation::Reading>(x))
                     <<'\t'<<l<<'\t'<<upper::display(l)<<'\n';
        }
    }
    return std::cout.good()?0:2;
} catch(const std::exception& e) { std::cerr<<e.what()<<'\n';return 3; }
