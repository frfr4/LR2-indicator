#include "../../identifiability/events/events.hpp"
#include <iomanip>
#include <iostream>

namespace cr = chart_radar;
namespace v = cr::v53;
namespace op = v::open_n;

// This diagnostic substitutes only two basis functions above their stored
// unit. At u=1 both tangents agree in value and derivative with S.
struct Motor {
    double original;
    double tangent;
    size_t extended;
};

Motor motor(const v::field::Reading& x) {
    constexpr auto axis=v::independent::Coordination;
    v::fingers::Reading r{};
    std::copy_n(x.begin(),r.size(),r.begin());
    double old=.62*v::fingers::motor(axis,r),tangent=old;
    size_t count=0;
    for (size_t i=0;i<160;++i) {
        const double u=r[i]/v::fingers::unit[axis][i];
        const auto& w=v::fingers::weight[axis];
        const double a=w[i]*2.*u/(1.+u);
        const double b=w[i+v::fingers::CountFeatures]*2.*u*u/(1.+u*u);
        old+=a+b;
        if(u>1.) {
            ++count;
            tangent+=w[i]*(1.+.5*(u-1.))+w[i+v::fingers::CountFeatures]*u;
        } else {
            tangent+=a+b;
        }
    }
    return {500.*old,500.*tangent,count};
}

struct Tech {
    double pre_unit;
    double before_balance;
    double raw;
    double shown;
};

Tech propagate(const cr::v44::Sections& m,double raw_motor) {
    constexpr auto a=v::independent::Coordination;
    const auto& x=m.actions[a];
    const double pressure=op::pressure(x);
    const double core=op::core(a,x,op::specific(a,x,op::motorMap(raw_motor)),pressure);
    const double r=v::range_m::rate(a,x);
    const double rate=op::ref::points*std::sqrt(.5*r)*v::upper::ramp((r-.55)/.90);
    const double ratio=std::sqrt(raw_motor/op::ref::motor*pressure/op::ref::pressure);
    const double intensity=op::ref::points*std::pow(ratio,1.65);
    const double risk=std::exp(v::transfer::headerSlope*x[v::field::Risk]);
    const double pre=std::max(core,std::max(rate,intensity)*risk);
    const double source=op::cents(pre*x[v::field::Unit]);
    const double final=v::balance::scaled(1,source,m.actionLoad.peak[1],m.actionLoad.work[1]);
    return {pre,source,final,op::cents(final)};
}

int main() try {
    constexpr auto a=v::independent::Coordination;
    std::cout << std::setprecision(17) << "md5\traw_motor\talternative_motor\tbefore_balance\talternative_before_balance"
              << "\told_unrounded\talternative_unrounded\talternative_tech\textended_inputs\tmax_baseline_error"
              << "\tNOTES\tTECH\tDELAY\tJACK\tCHORD\tSTAMINA\tSCRATCH\tSOF-LAN\n";
    for(std::string file; std::getline(std::cin,file);) {
        const std::filesystem::path path(file);
        const auto md=path.stem().string();
        const auto timeline=cr::event_sidecar::read(path,cr::event_sidecar::catalogSeed(md));
        const auto m=cr::v44::measure(timeline.chart,timeline.tempo);
        const auto scores=cr::v44::scores(m);
        const auto x=motor(m.actions[a]);
        const auto baseline=propagate(m,x.original),alternative=propagate(m,x.tangent);
        const auto& original=m.actions[a];
        const double actualSource=v::returns_o::points(a,original);
        const double actualRaw=v::balance::scaled(1,actualSource,m.actionLoad.peak[1],m.actionLoad.work[1]);
        const double error=std::max({std::abs(x.original-op::motor(a,original)),
            std::abs(baseline.pre_unit-op::unscaled(a,original)),
            std::abs(baseline.before_balance-actualSource),std::abs(baseline.raw-actualRaw),
            std::abs(baseline.shown-scores[cr::detailOrder[1]])});
        if(!(error<1e-8) || !std::isfinite(alternative.raw))
            throw std::runtime_error("동결 S 재현 또는 접선 유한성 실패");
        std::cout << md << '\t' << x.original << '\t' << x.tangent << '\t' << baseline.before_balance
                  << '\t' << alternative.before_balance << '\t' << baseline.raw << '\t' << alternative.raw
                  << '\t' << alternative.shown << '\t' << x.extended << '\t' << error;
        for(auto axis:cr::detailOrder) std::cout << '\t' << scores[axis];
        std::cout << '\n';
    }
    return std::cin.eof() && std::cout.good() ? 0 : 1;
} catch(const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
